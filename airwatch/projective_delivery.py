"""Replay stereo query deadlines on the frozen moving lens study and the same 1 Hz draws."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from .frozen_pairs import create
from .moving_audit import px,Q
from .queue_deadlines import compare,quality
from .reserve_protocol import digest

# (post-epoch waiting budget in seconds, maximum age in 100 ms ticks)
POLICIES={'offline':(None,0),'wait33':(1/30,0),'wait50':(.05,0),'wait100':(.1,0),
          'now100':(0.,1),'now200':(0.,2),'project33':(1/30,2),
          'project50':(.05,2),'project100':(.1,2)}
# Use one ordered queue. Times for A and control grouping are borrowed from the trim trace.
QUEUES=('parallel','serial','parallel_extra8')
ARMS=('oracle_guard','scale_only_guard','similarity_guard')
DDL="""
CREATE TABLE sources(sha TEXT PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,
 sky TEXT,aircraft TEXT,start_s REAL,seed_hex TEXT,UNIQUE(cohort,take_id));
CREATE TABLE schedules(id INTEGER PRIMARY KEY,sha TEXT REFERENCES sources,mode TEXT,queue TEXT,
 control_trace TEXT,trace TEXT,UNIQUE(sha,mode,queue));
CREATE TABLE frames(id INTEGER REFERENCES schedules,slot INTEGER,first_s REAL,second_s REAL,group_s REAL,
 service_s REAL,finish_s REAL,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE queries(id INTEGER REFERENCES schedules,policy TEXT,tick INTEGER,t_s REAL,source_tick INTEGER,
 age_s REAL,completion_s REAL,status TEXT,along_m REAL,vertical_m REAL,speed_mps REAL,
 PRIMARY KEY(id,policy,tick)) WITHOUT ROWID;
CREATE TABLE draws(id INTEGER REFERENCES schedules,policy TEXT,draw INTEGER,early INTEGER,late INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,support_code TEXT,
 PRIMARY KEY(id,policy,draw)) WITHOUT ROWID;
CREATE VIEW timing AS SELECT * FROM schedules JOIN sources USING(sha) JOIN frames USING(id);
CREATE VIEW positions AS SELECT * FROM schedules JOIN sources USING(sha) JOIN queries USING(id);
CREATE VIEW evidence AS SELECT * FROM schedules JOIN sources USING(sha) JOIN draws USING(id);
"""


def clock(services,queue):
    if queue not in QUEUES:
        raise ValueError('unknown queue')
    finished=0.
    prev=-1
    for slot,a,b,g in services:
        if not (prev<slot<480 and min(a,b,g)>=0. and np.isfinite([a,b,g]).all()):
            raise ValueError('invalid service trace')
        prev=slot
        sec=(a+b if queue=='serial' else max(a,b))+g
        if queue=='parallel_extra8':
            sec+=.008
        finished=max(finished,slot/30.)+sec
        yield slot,a,b,g,sec,finished


def select(est,done,policy):
    wait,steps=POLICIES[policy]
    x,bad,labels=est
    slots=np.rint(Q*30.).astype(int)
    available=np.isfinite(x).all(axis=(1,2))
    if any(s not in done for s in slots[available]):
        raise ValueError('state without exposure')
    out=np.full_like(x,np.nan)
    flags=np.zeros_like(bad)
    source=np.full(len(Q),-1,int)
    reasons=[]
    for i,s in enumerate(slots):
        limit=np.inf if wait is None else s/30.+wait
        reason='unprocessed' if s not in done else 'late' if done[s]>limit else 'no_fix'
        for j in range(i,max(-1,i-steps-1),-1):
            if available[j] and done[slots[j]]<=limit:
                source[i]=j
                out[i]=x[j]
                out[i,0]+=x[j,1]*((s-slots[j])/30.)
                # These flags come from the scorer. They cannot suppress a published state.
                flags[i]=bad[j]
                reason='unsupported' if flags[i] else 'supported'
                break
        reasons.append(reason)
    return (out,flags,np.where(source==np.arange(len(Q)),labels,None)),source,reasons


def states(parent,key,mode):
    rows=list(parent.execute("""SELECT tick,t_s,status,vote,e,north,up,ve,vn,vu FROM states
        WHERE sha=? AND mode=? ORDER BY tick""",(key,mode)))
    if [r[:2] for r in rows]!=list(enumerate(Q)):
        raise ValueError('unexpected epochs')
    x=np.array([r[4:] for r in rows],float).reshape(-1,2,3)
    finite=np.isfinite(x)
    if not np.array_equal(finite.all(axis=(1,2)),[r[2]!='missing' for r in rows]) or not np.array_equal(
            finite.any(axis=(1,2)),finite.all(axis=(1,2))):
        raise ValueError('partial state or unexpected missing value')
    return x,np.array([r[2]=='unsupported' for r in rows]),np.array([r[3] for r in rows],object)


def evidence(est,actor,pos,axis):
    rows=list(compare(est,actor,pos,axis))
    if [r[0] for r in rows]!=list(range(256)):
        raise ValueError('missing histories')
    if any(r[5]=='unsupported' for r in rows):
        raw=est[0],np.zeros_like(est[1]),est[2]
        for r,q in zip(rows,compare(raw,actor,pos,axis),strict=True):
            if q[:3]!=r[:3] or r[5]=='unsupported' and q[3] is None:
                raise ValueError('different timing histories')
            yield (*q,r[5])
    else:
        for r in rows:
            yield (*r,r[5])


def check_control(parent,key,mode,rows):
    trial=parent.execute("""SELECT draw,early,late,low_m,high_m,control,minus40,plus40,support_code
           FROM emitted WHERE sha=? AND mode=? ORDER BY draw""",(key,mode))
    for ref,r in zip(trial,rows,strict=True):
        if r[:3]!=ref[:3] or r[5:]!=ref[5:]:
            raise ValueError('offline evidence changed')
        if (r[3] is None)!=(ref[3] is None) or r[3] is not None and max(
                abs(r[k]-ref[k]) for k in (3,4))>1.e-7:
            raise ValueError('offline interval changed')


def run(a,db,stop):
    db.executescript(DDL)
    axis=px.pair.basis()[0]
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as parent:
        meta={k:json.loads(v) for k,v in parent.execute('SELECT * FROM meta')}
        if meta['study']!='projective_audit_v1' or meta['timing']['runway_axis_enu']!=axis.tolist():
            raise ValueError('different input protocol')
        db.executemany('INSERT INTO meta VALUES (?,?)',[
            ('parent',json.dumps(meta)),('delivery',json.dumps(dict(arms=ARMS,policies=POLICIES,
             queues=QUEUES,units='seconds, metres, metres per second, 100 ms ticks, 30 Hz slots')))])
        for n,row in enumerate(parent.execute('SELECT * FROM sources ORDER BY config,sky'),1):
            stop()
            db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',row)
            key,_,_,config,_,actor,start,_=row
            _,t0,aircraft,point,_=px.reference(config)
            if (start,actor)!=(t0,aircraft):
                raise ValueError('different trajectory')
            def pos(t):
                return point(start+t)
            trace,job=parent.execute("SELECT trace,job FROM runs WHERE sha=? AND mode='trim'",(key,)).fetchone()
            control=a.fixed/f'job{job:03}'/'motion.json'
            if digest(control)!=trace:
                raise ValueError('changed control')
            first=[(r['slot'],r['seconds'][1],r['seconds'][3]) for r in json.loads(
                    control.read_bytes())['samples']]
            for mode in ARMS:
                stop()
                reg=mode.removesuffix('_guard')
                shot=parent.execute('SELECT trace FROM runs WHERE sha=? AND mode=?',(key,mode)).fetchone()[0]
                second=parent.execute("""SELECT slot,total_b_s FROM slots WHERE sha=? AND mode=?
                       AND reason!='no_image' ORDER BY slot""",(key,reg))
                services=[]
                for (s,left,group),(j,right) in zip(first,second,strict=True):
                    if s!=j:
                        raise ValueError('service inputs differ')
                    services.append((s,left,right,group))
                original=states(parent,key,mode)
                for queue in QUEUES:
                    idx=db.execute('INSERT INTO schedules VALUES (NULL,?,?,?,?,?)',
                                   (key,mode,queue,trace,shot)).lastrowid
                    timings=list(clock(services,queue))
                    db.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?)',((idx,*r) for r in timings))
                    done={r[0]:r[-1] for r in timings}
                    for policy in POLICIES:
                        x,src,reasons=select(original,done,policy)
                        db.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           ((idx,policy,*r) for r in quality(x,src,reasons,done,pos,axis)))
                        calls=list(evidence(x,actor,pos,axis))
                        if policy=='offline':
                            check_control(parent,key,mode,calls)
                        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                       ((idx,policy,*r) for r in calls))
            if digest(control)!=trace:
                raise ValueError('source changed')
            db.commit()
            print('Audited',n,'of 15',flush=True)
    m=len(ARMS)*len(QUEUES)*len(POLICIES)*15
    for table,expected in [('queries',131*m),('draws',256*m),('frames',7169*len(ARMS)*len(QUEUES))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=expected:
            raise ValueError('incomplete table '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','fixed','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files={k:Path(__file__).with_name(k+'.py') for k in ('projective_delivery','projective_audit',
        'queue_deadlines','absolute_gap','persistent_trials','age_provenance_trials','moving_audit',
        'timing_hints','frozen_pairs','analysis_export')}
    files.update(source=a.source,flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'projective_delivery_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
