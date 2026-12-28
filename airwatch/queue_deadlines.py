"""Evaluate optical deadlines on paired KDAB replays with measured service traces."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from . import latest_replay
from .absolute_gap import estimate
from .analysis_export import metadata
from .analysis_store import encode,validate
from .latest_replay import schedule,services
from .moving_audit import Q,px,replay,selected
from .persistent_trials import observations
from .reserve_protocol import digest,identifier

# Values are wait budget after target epoch and maximum extrapolation, both in ms.
POLICIES={'exact':(None,0),'wait50':(50,0),'wait100':(100,0),
          'project0':(0,200),'project50':(50,200),'project100':(100,200)}
SCHEMA="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(take_id INTEGER,queue TEXT,profile TEXT,pair_id INTEGER,
 trajectory TEXT,weather TEXT,aircraft TEXT,seed_hex TEXT,source_sha256 TEXT,
 retracked INTEGER,PRIMARY KEY(take_id,queue)) WITHOUT ROWID;
CREATE TABLE frames(take_id INTEGER,queue TEXT,slot INTEGER,service_s REAL,
 completion_s REAL,lag_s REAL,rerun_service_s REAL,
 PRIMARY KEY(take_id,queue,slot),FOREIGN KEY(take_id,queue) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE queries(take_id INTEGER,queue TEXT,policy TEXT,tick INTEGER,
 target_s REAL,source_tick INTEGER,age_s REAL,completion_s REAL,reason TEXT,
 along_m REAL,height_m REAL,speed_mps REAL,
 PRIMARY KEY(take_id,queue,policy,tick),FOREIGN KEY(take_id,queue) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE comparisons(take_id INTEGER,queue TEXT,policy TEXT,draw INTEGER,
 early_used INTEGER,late_used INTEGER,lower_m REAL,upper_m REAL,
 control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(take_id,queue,policy,draw),FOREIGN KEY(take_id,queue) REFERENCES runs) WITHOUT ROWID;
"""


def deliver(est,done,policy):
    """Select only finished estimates at or before the desired epoch. No truth input."""
    wait,project=POLICIES[policy]
    x,bad,labels=est
    available=np.isfinite(x).all(axis=(1,2))
    slots=np.rint(Q*30.).astype(int)
    if any(s not in done for s in slots[available]):
        raise ValueError('estimate on an unprocessed exposure')
    out=np.full_like(x,np.nan)
    flags=np.zeros_like(bad)
    source=np.full(len(Q),-1,int)
    reasons=[]
    for i,s in enumerate(slots):
        limit=np.inf if wait is None else s/30.+wait/1000.
        reason=('unprocessed' if s not in done else 'late' if done[s]>limit else 'no_fix')
        for j in range(i,max(-1,i-project//100-1),-1):
            if available[j] and done[slots[j]]<=limit:
                source[i]=j
                out[i]=x[j]
                out[i,0]+=x[j,1]*((s-slots[j])/30.)
                # Post-hoc scoring flags never select a candidate.
                flags[i]=bad[j]
                reason='unsupported' if flags[i] else 'supported'
                break
        reasons.append(reason)
    return (out,flags,np.where(source==np.arange(len(Q)),labels,None)),source,reasons


def quality(est,src,reasons,done,pos,axis):
    delta=est[0][:,0]-pos(Q)
    error=est[0][:,1]-(pos(Q+.05)-pos(Q-.05))/.1
    for i,j in enumerate(src):
        if j<0:
            yield (i,float(Q[i]),None,None,None,reasons[i],None,None,None)
        else:
            yield (i,float(Q[i]),int(j),(i-int(j))*.1,done[round(Q[j]*30)],reasons[i],
                   float(delta[i]@axis),float(delta[i,2]),float(error[i]@axis))


def compare(est,actor,pos,axis):
    t,active,v,residual,_,channels,bad,_=observations(est,actor,pos,axis)
    result=estimate(residual,v,t,active,*channels['paired']).late
    early=(active&(t>=1.3)&(t<6.7)).sum(-1)
    late=(active&(t>=9.3)&(t<14.7)).sum(-1)
    labels=[result.classify(d) for d in (0,-40,40)]
    for i,ok in enumerate(result.eligible):
        if not ok or bad[i]:
            verdict='unsupported' if ok else 'missing'
            values=(None,None,verdict,verdict,verdict)
        else:
            values=(float(result.lower[i]),float(result.upper[i]),
                    *(next(k for k,b in x.items() if b[i]) for x in labels))
        yield (i,int(early[i]),int(late[i]),*values)


def baseline(db,take):
    rows=list(db.execute("""SELECT tick,t_s,status,predicted_type,
      estimated_e_m,estimated_n_m,estimated_u_m,estimated_ve_mps,estimated_vn_mps,estimated_vu_mps
      FROM states WHERE take_id=? ORDER BY tick""",(take,)))
    if [r[:2] for r in rows]!=list(enumerate(Q)):
        raise ValueError('query schedule changed')
    return (np.array([r[4:] for r in rows],float).reshape(-1,2,3),
            np.array([r[2]=='unsupported' for r in rows]),np.array([r[3] for r in rows],object))


def rerun(root,take,record,arm,source,shot,sky,profile,slots,fleet,start,actor):
    path=root/str(take)
    raw=path/'motion.json'
    if (record!=dict(output=digest(raw),mask=identifier(sorted(slots)),source=source)
            or (path/'complete').read_text()!='registered/'+arm):
        raise ValueError('re-tracking source or mask changed')
    contents=json.loads(raw.read_text())
    m=contents['summary']
    if ((m['shot'],m['sky'],m['profile'],m['mode'])!=(shot,sky,profile,'registered')
            or [r['slot'] for r in contents['samples']]!=sorted(slots)):
        raise ValueError('rerun mismatch')
    measured={r['slot']:r['seconds'][-1] for r in contents['samples']}
    return selected(*replay(contents),fleet,start,actor),measured


def check_baseline(db,take,scored):
    ref=list(db.execute("""SELECT draw,lower_m,upper_m,decision FROM outcomes
       WHERE take_id=? AND method='paired' AND onset='none' AND shift_m=0 ORDER BY draw""",(take,)))
    for (k,lo,hi,label),row in zip(ref,scored,strict=True):
        if k!=row[0] or label!=row[5] or (lo is None)!=(row[3] is None):
            raise ValueError('original decision changed')
        if lo is not None and max(abs(lo-row[3]),abs(hi-row[4]))>1.e-7:
            raise ValueError('original interval changed')

def populate(db,out,root,manifest,stop):
    axis=px.pair.basis()[0]
    settings=dict(db.execute("SELECT * FROM metadata"))
    for k,v in metadata(axis).items():
        if k not in ('model_weight_hash','study','implementation_sha256') and settings[k]!=encode(v):
            raise ValueError('source settings differ for '+k)
    if json.loads(settings['study'])!='paired_models_v1':
        raise ValueError('wrong source protocol')
    files=('queue_deadlines','latest_replay','moving_audit','persistent_trials','absolute_gap',
           'timing_hints','age_interval','live_group_audit')
    info=dict(protocol='queue_deadlines_v2',manifest=manifest,policies=POLICIES,
              implementation={n:digest(Path(__file__).with_name(n+'.py')) for n in files},
              created_utc=datetime.now(timezone.utc).isoformat(),source_metadata={k:json.loads(v) for k,v in settings.items()})
    out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in info.items()])
    seen=set()
    for take,arm,pair,source,shot,sky,actor,model,seed in db.execute("""
      SELECT id,profile,pair_id,s.input_sha256,trajectory,weather,aircraft,detector,seed_hex
      FROM takes t JOIN source_pairs s ON id=take_id ORDER BY id"""):
        stop()
        fleet,start,truth,point,_=px.reference(shot)
        if truth!=actor:
            raise ValueError('changed aircraft')
        def pos(t):
            return point(t+start)
        rows=services(db,take)
        fifo=schedule(rows,False)
        saved=list(db.execute('SELECT slot,fifo_delay_s FROM service WHERE take_id=? ORDER BY slot',(take,)))
        if any(abs(fifo[s]-s/30.-lag)>1.e-9 for s,lag in saved):
            raise ValueError('FIFO delivery model differs')
        original=baseline(db,take)
        for queue in ('fifo','latest','reclocked'):
            done=fifo if queue=='fifo' else schedule(rows,True)
            changed=len(done)!=len(rows)
            if changed and queue=='latest':
                seen.add(str(take))
                est,measured=rerun(root,take,manifest['takes'][str(take)],arm,source,
                                   shot,sky,model,done,fleet,start,actor)
                rerun_data=est,measured
            elif changed:
                # Stress the frozen selection with the actual second-pass costs.
                # Do not discard any more frames without re-running the model.
                est,measured=rerun_data
                done=schedule(sorted(measured.items()),False)
            else:
                est,measured=original,{}
            out.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (take,queue,arm,pair,shot,sky,actor,seed,source,int(changed)))
            out.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?)',
                ((take,queue,s,c,done.get(s),done[s]-s/30. if s in done else None,measured.get(s))
                 for s,c in rows))
            for policy in POLICIES:
                key=take,queue,policy
                delivered,src,reasons=deliver(est,done,policy)
                out.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                    (key+r for r in quality(delivered,src,reasons,done,pos,axis)))
                scored=list(compare(delivered,actor,pos,axis))
                if len(scored)!=256:
                    raise ValueError('wrong draw count')
                if policy=='exact' and not changed:
                    check_baseline(db,take,scored)
                out.executemany('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                (key+r for r in scored))
    if seen!=set(manifest['takes']):
        raise ValueError('unexpected replay outputs')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('reruns',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat)
    parser.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=parser.parse_args()
    if a.output.exists() or a.output.suffix!='.sqlite' or (a.until and not a.until.tzinfo):
        parser.error('use a fresh .sqlite path and include a UTC offset on deadlines')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent,a.reruns])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    manifest=json.loads((a.reruns/'manifest.json').read_text())
    if (manifest['database']!=digest(a.source) or manifest['protocol']!='latest_only_v1'
            or manifest['implementation']!=digest(Path(latest_replay.__file__))):
        raise ValueError('replay provenance differs')
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        stage=Path(tmp)/'output.sqlite'
        db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
        out=sqlite3.connect(stage)
        try:
            validate(db)
            out.executescript('PRAGMA user_version=2;PRAGMA foreign_keys=ON;'+SCHEMA)
            populate(db,out,a.reruns,manifest,stop)
            n=out.execute('SELECT count(*) FROM runs').fetchone()[0]
            if (not n or out.execute('PRAGMA integrity_check').fetchone()!=('ok',)
                    or out.execute('PRAGMA foreign_key_check').fetchone()
                    or out.execute('SELECT count(*) FROM queries').fetchone()[0]!=n*len(POLICIES)*131
                    or out.execute('SELECT count(*) FROM comparisons').fetchone()[0]!=n*len(POLICIES)*256):
                raise ValueError('incomplete results')
            out.commit()
        finally:
            db.close()
            out.close()
        stop()
        if a.output.exists() or manifest['database']!=digest(a.source):
            raise ValueError('destination occupied or input changed')
        stage.rename(a.output)
        print('Verified schedules',n)


if __name__=='__main__':
    main()
