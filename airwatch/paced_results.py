"""Audit paced 30 Hz camera jobs, fixed-budget optical queries and 1 Hz comparisons."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from . import paced_dispatch
from .analysis_export import metadata
from .analysis_store import encode
from .deadline_report import percentile
from .moving_audit import selected,replay,px,Q
from .paced_dispatch import VIEWS,MODES,RATE,order,audit
from .queue_deadlines import POLICIES,deliver,quality,compare
from .reserve_protocol import digest,identifier
from .vote_persistence import replay as vote

DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY,block INTEGER,view INTEGER,rank INTEGER,mode TEXT,
 config TEXT,weather TEXT,aircraft TEXT,seed_hex TEXT,source_sha256 TEXT,trace_sha256 TEXT,
 started_utc TEXT,UNIQUE(block,view,mode),UNIQUE(block,view,rank));
CREATE TABLE frames(run INTEGER REFERENCES runs,slot INTEGER,dispatch_s REAL,decoded_s REAL,
 completion_s REAL,lag_s REAL,registered INTEGER,status TEXT,PRIMARY KEY(run,slot)) WITHOUT ROWID;
CREATE TABLE queries(run INTEGER REFERENCES runs,policy TEXT,tick INTEGER,target_s REAL,
 source_tick INTEGER,age_s REAL,completion_s REAL,reason TEXT,along_m REAL,height_m REAL,
 speed_mps REAL,instant TEXT,held TEXT,label_age_s REAL,label_status TEXT,
 PRIMARY KEY(run,policy,tick)) WITHOUT ROWID;
CREATE TABLE comparisons(run INTEGER REFERENCES runs,policy TEXT,draw INTEGER,
 early_used INTEGER,late_used INTEGER,lower_m REAL,upper_m REAL,
 control TEXT,minus40 TEXT,plus40 TEXT,PRIMARY KEY(run,policy,draw)) WITHOUT ROWID;
"""


def frame_rows(record):
    samples={row['slot']:row for row in record['samples']}
    for s in record['arrivals']:
        if s not in samples:
            yield s,None,None,None,None,None,'replaced' if record['mode']=='latest' else 'decimated'
            continue
        r=samples[s]
        yield (s,r['dispatch_s'],r['decoded_s'],r['completion_s'],r['completion_s']-s/RATE,
               int(r['available']),'processed')


def labels(states):
    x,_,names=states
    visible=np.isfinite(x).all(axis=(1,2))
    stream=[(t,v,k if v else None) for t,v,k in zip(Q,visible,names,strict=True)]
    current=vote(stream,'instant')
    held=vote(stream,'last300')
    for (name,_,_),(result,age,status) in zip(current,held,strict=True):
        yield name,result,float(age) if age is not None else None,status


def ingest(db,root,number,plan,manifest,source):
    block,view,rank,mode=plan
    folder=root/f'run{number:02}'
    info=json.loads((folder/'complete.json').read_text())
    path=folder/'motion.json'
    if (info['number']!=number or info['protocol']!=identifier(manifest)
            or info['trace']!=digest(path)):
        raise ValueError('trace or protocol changed')
    record=json.loads(path.read_text())
    audit(record)
    m=record['summary']
    shot,sky=VIEWS[view]
    if ((m['shot'],m['sky'],m['profile'],record['mode'])!=(shot,sky,'Guarded 811',mode)
            or m['mode']!='registered' or not m['group']):
        raise ValueError('incorrect recording')
    signature=identifier([record['arrivals'],record['cameras']])
    if source.setdefault(view,signature)!=signature:
        raise ValueError('input slots or cameras differ between passes')
    fleet,start,actor,point,_=px.reference(shot)
    seed=px.pair.replay.source.base.signature(['strip','acquisition_v1_'+actor,31002000])[:16]
    db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
        (number,*plan,shot,sky,actor,seed,manifest['inputs'][view],info['trace'],info['start_utc']))
    db.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?)',
                   ((number,*r) for r in frame_rows(record)))
    done={r['slot']:r['completion_s'] for r in record['samples']}
    est=selected(*replay(record),fleet,start,actor)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(t+start)
    for policy in POLICIES:
        fit,src,reasons=deliver(est,done,policy)
        measurements=quality(fit,src,reasons,done,pos,axis)
        db.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ((number,policy,*r,*label) for r,label in zip(measurements,labels(fit),strict=True)))
        db.executemany('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?,?,?,?)',
            ((number,policy,*r) for r in compare(fit,actor,pos,axis)))


def build(folder,target):
    manifest=json.loads((folder/'manifest.json').read_text())
    if (manifest['study']!='paced_dispatch_v1' or manifest['order']!=[list(x) for x in order()]
            or manifest['rate_hz']!=RATE or manifest['controller']!=digest(Path(paced_dispatch.__file__))
            or len(set(manifest['inputs']))!=len(VIEWS)):
        raise ValueError('unrecognized paced experiment')
    if target.exists() or target.suffix!='.sqlite':
        raise ValueError('expected a new SQLite path')
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage=Path(tmp)/'records.sqlite'
        db=sqlite3.connect(stage)
        try:
            db.executescript('PRAGMA foreign_keys=ON;PRAGMA user_version=1;'+DDL)
            meta=metadata(px.pair.basis()[0])
            meta.update(study='paced_results_v1',manifest=manifest,policies=POLICIES,
                        model_weight_hash=manifest['config']['model_sha256'],
                        methods=['paired'],faults=[['none',0],['full',-40],['full',40]],
                        created_utc=datetime.now(timezone.utc).isoformat())
            for name in ['paced_results','queue_deadlines','vote_persistence','deadline_report']:
                meta['implementation_sha256'][name]=digest(Path(__file__).with_name(name+'.py'))
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in meta.items()])
            sources={}
            for number,job in enumerate(order(),1):
                if any((d/'STOP').exists() for d in (folder,folder.parent,folder.parent/'clock12',folder.parent.parent)):
                    raise InterruptedError('stopped')
                ingest(db,folder,number,job,manifest,sources)
            n=len(list(order()))*len(POLICIES)
            if (db.execute('SELECT count(*) FROM queries').fetchone()[0]!=n*131
                    or db.execute('SELECT count(*) FROM comparisons').fetchone()[0]!=n*256
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or db.execute('PRAGMA integrity_check').fetchone()!=('ok',)):
                raise ValueError('incomplete paced experiment')
            db.commit()
        finally:
            db.close()
        if target.exists():
            raise FileExistsError(target)
        stage.rename(target)

def summarize(db):
    db.row_factory=sqlite3.Row
    for mode in MODES:
        for block in ('all',0,1,2):
            rows=list(db.execute("SELECT * FROM runs WHERE mode=? AND (?='all' OR block=?)",
                                 (mode,block,block)))
            ids={r['id']:r['aircraft'] for r in rows}
            if len(ids)!=len(VIEWS)*(3 if block=='all' else 1):
                raise ValueError('missing run')
            marks=','.join('?' for _ in ids)
            frames=list(db.execute(f'SELECT * FROM frames WHERE run IN ({marks})',tuple(ids)))
            used=[r for r in frames if r['lag_s'] is not None]
            lag=[1000.*r['lag_s'] for r in used]
            waiting=[1000.*(r['dispatch_s']-r['slot']/RATE) for r in used]
            service=[1000.*(r['completion_s']-r['dispatch_s']) for r in used]
            for policy in POLICIES:
                def read(table):
                    return list(db.execute(f'SELECT * FROM {table} WHERE run IN ({marks}) AND policy=?',
                                           (*ids,policy)))
                queries=read('queries')
                ok=[r for r in queries if r['reason']=='supported']
                comparisons=read('comparisons')
                usable=[r for r in comparisons if r['control'] not in ('missing','unsupported')]
                stats=dict(mode=mode,block=block,policy=policy,takes=len(rows),arrivals=len(frames),
                    processed=len(used),registered=sum(r['registered'] for r in used),
                    waiting_p95_ms=percentile(waiting,95),service_p95_ms=percentile(service,95),
                    lag_p95_ms=percentile(lag,95),lag_max_ms=percentile(lag,100),
                    late100=sum(v>100. for v in lag),queries=len(queries),positions=len(ok),
                    unsupported=sum(r['reason']=='unsupported' for r in queries),
                    extrapolated=sum(r['age_s']>0. for r in ok),
                    outside20=sum(abs(r['along_m'])>20. for r in ok),draws=len(comparisons),
                    usable=len(usable),false_direction=sum(r['control'] in ('ahead','behind') for r in usable),
                    ahead_correct=sum(r['plus40']=='ahead' for r in usable),
                    behind_correct=sum(r['minus40']=='behind' for r in usable))
                for name in ('along_m','speed_mps','height_m'):
                    stats['mae_'+name]=round(sum(abs(r[name]) for r in ok)/len(ok),5) if ok else None
                for name in ('instant','held'):
                    stats[name+'_called']=sum(r[name] is not None for r in ok)
                    stats[name+'_correct']=sum(r[name]==ids[r['run']] for r in ok)
                yield stats


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('database',type=Path)
    p.add_argument('summary',type=Path)
    a=p.parse_args()
    if a.summary.exists() or a.summary.suffix!='.csv':
        p.error('provide a fresh summary CSV')
    build(a.folder,a.database)
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(summarize(db))
        with a.summary.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        print('Released',len(rows),'paced groups')
    finally:
        db.close()


if __name__=='__main__':
    main()
