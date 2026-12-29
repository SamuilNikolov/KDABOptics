"""Measure overlap and explicit track failures on identical ordered stereo service traces."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from . import projective_delivery as base
from .frozen_pairs import create
from .moving_audit import Q,px
from .queue_deadlines import quality
from .reserve_protocol import digest

# Number of pairs allowed in flight, separate B preprocessing, extra downstream seconds.
QUEUES={'parallel':(1,False,0.),'parallel_extra8':(1,False,.008),
        'two':(2,False,0.),'two_extra8':(2,False,.008),
        'three_extra8':(3,False,.008),'split_extra8':(3,True,.008),
        'split':(3,True,0.)}
# Base budget and number of consecutive previous valid queries required to extrapolate.
RULES={'offline':('offline',0),'wait33':('wait33',0),'project33':('project33',0),
       'stop33':('project33',1),'history33':('project33',3),'wait50':('wait50',0),
       'stop50':('project50',1),'now200':('now200',0),'stop0':('now200',1)}
ARM='similarity_guard'
EXTRA="""
CREATE TABLE stages(id INTEGER,slot INTEGER,admitted REAL,first_done REAL,prep_done REAL,
 second_done REAL,join_start REAL,prep_s REAL,PRIMARY KEY(id,slot),
 FOREIGN KEY(id,slot) REFERENCES frames) WITHOUT ROWID;
CREATE VIEW pipeline AS SELECT * FROM timing JOIN stages USING(id,slot);
"""


def schedule(rows,queue):
    limit,split,penalty=QUEUES[queue]
    left=prep=right=joined=0.
    history=[]
    prev=-1
    for slot,a,b,g,p in rows:
        if (not prev<slot<480 or not np.isfinite([a,b,g,p]).all() or
                min(a,b,g,p)<0 or p>b):
            raise ValueError('inconsistent trace')
        prev=slot
        admit=max(slot/30.,history[-limit] if len(history)>=limit else 0.)
        left=max(admit,left)+a
        # Only in the split schedule may the next B image start preparation
        # while inference for a previous image is still consuming the B worker.
        prep=max(admit,prep if split else right)+p
        right=max(prep,right)+(b-p)
        start=max(left,right,joined)
        joined=start+g+penalty
        history.append(joined)
        yield slot,a,b,g,max(a,b)+g+penalty,joined,admit,left,prep,right,start,p


def select(original,done,rule):
    policy,n=RULES[rule]
    out,src,reasons=base.select(original,done,policy)
    if n:
        wait=base.POLICIES[policy][0]
        values,flags,votes=out
        finite=np.isfinite(original[0]).all(axis=(1,2))
        slots=np.rint(Q*30).astype(int)
        for i,j in enumerate(src):
            if j<0 or i==j:
                continue
            limit=slots[i]/30.+wait
            # A missing exposure is different from a finished query that found no position.
            if any(done.get(slots[k],np.inf)<=limit and not finite[k] for k in range(j+1,i+1)):
                reasons[i]='failed_fit'
            elif j+1<n or any(done.get(slots[k],np.inf)>limit or not finite[k] for k in range(j+1-n,j+1)):
                reasons[i]='short_run'
            else:
                continue
            src[i]=-1
            values[i]=np.nan
            flags[i]=False
            votes[i]=None
    return out,src,reasons


def check_previous(parent,key,queue,policy,rows):
    ref=parent.execute("""SELECT e.draw,e.early,e.late,e.low_m,e.high_m,e.control,
        e.minus40,e.plus40,e.support_code FROM evidence e
        WHERE sha=? AND mode=? AND queue=? AND policy=? ORDER BY draw""",(key,ARM,queue,policy))
    for old,new in zip(ref,rows,strict=True):
        if old!=new:
            raise ValueError('previous comparison changed')


def run(a,db,stop):
    db.executescript(base.DDL+EXTRA)
    axis=px.pair.basis()[0]
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as src,closing(
            sqlite3.connect(a.budget.resolve().as_uri()+'?mode=ro',uri=True)) as cost:
        meta={k:json.loads(v) for k,v in cost.execute('SELECT * FROM meta')}
        if (meta['study']!='projective_delivery_v1' or meta['hashes']['source']!=digest(a.source)
            or meta['hashes']['projective_delivery']!=digest(Path(base.__file__))):
            raise ValueError('unexpected input, upstream code or costs')
        db.executemany('INSERT INTO meta VALUES (?,?)',[
           ('parent',json.dumps(meta)),('pipeline',json.dumps(dict(queues=QUEUES,rules=RULES,
             arm=ARM,unit='seconds, metres, metres per second, 100 ms queries, 30 Hz exposures')))])
        for n,row in enumerate(src.execute('SELECT * FROM sources ORDER BY config,sky'),1):
            stop()
            db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',row)
            key,_,_,config,_,actor,start,_=row
            _,t0,aircraft,point,_=px.reference(config)
            if (start,actor)!=(t0,aircraft):
                raise ValueError('different trajectory')
            def pos(t):
                return point(start+t)
            original=base.states(src,key,ARM)
            inputs=list(cost.execute("""SELECT slot,first_s,second_s,group_s,finish_s,control_trace,trace
                FROM timing WHERE sha=? AND mode=? AND queue='parallel' ORDER BY slot""",(key,ARM)))
            prepare=src.execute("""SELECT slot,prep_s FROM slots WHERE sha=? AND mode='similarity'
                    AND reason!='no_image' ORDER BY slot""",(key,))
            services=[]
            for (s,left,right,g,*_),(j,p) in zip(inputs,prepare,strict=True):
                if s!=j:
                    raise ValueError('unmatched preprocessing times')
                services.append((s,left,right,g,p))
            for queue in QUEUES:
                stop()
                idx=db.execute('INSERT INTO schedules VALUES (NULL,?,?,?,?,?)',
                        (key,ARM,queue,*inputs[0][-2:])).lastrowid
                rows=list(schedule(services,queue))
                db.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?)',((idx,*r[:6]) for r in rows))
                db.executemany('INSERT INTO stages VALUES (?,?,?,?,?,?,?,?)',((idx,r[0],*r[6:]) for r in rows))
                done={r[0]:r[5] for r in rows}
                if queue in base.QUEUES:
                    old=list(cost.execute('''SELECT slot,finish_s FROM timing WHERE sha=? AND mode=? AND queue=?
                                              ORDER BY slot''',(key,ARM,queue)))
                    if len(done)!=len(old) or any(abs(done[s]-t)>1.e-9 for s,t in old):
                        raise ValueError('reference schedule changed')
                for rule in RULES:
                    x,ids,why=select(original,done,rule)
                    db.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                           ((idx,rule,*r) for r in quality(x,ids,why,done,pos,axis)))
                    calls=list(base.evidence(x,actor,pos,axis))
                    if queue in base.QUEUES and rule in base.POLICIES:
                        check_previous(cost,key,queue,rule,calls)
                    db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                    ((idx,rule,*r) for r in calls))
            print('Checked',n,'of 15',flush=True)
            db.commit()
    for table,num in [('frames',7169),('stages',7169),('queries',15*131*len(RULES)),
                      ('draws',15*256*len(RULES))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=num*len(QUEUES):
            raise ValueError('incomplete '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','budget','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files={k:Path(__file__).with_name(k+'.py') for k in ('stereo_stages','projective_delivery',
        'queue_deadlines','moving_audit','absolute_gap','persistent_trials','frozen_pairs')}
    files.update(source=a.source,budget=a.budget,flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'stereo_stages_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
