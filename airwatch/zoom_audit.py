"""Audit stereo outputs after all re-detections, keeping every scheduled check."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import numpy as np

from . import digital_zoom as zoom
from .analysis_export import states
from .frozen_pairs import create
from .moving_audit import selected,replay,px
from .queue_deadlines import compare
from .reserve_protocol import digest,identifier

DDL="""
CREATE TABLE sources(sha TEXT PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,
 sky TEXT,aircraft TEXT,start_s REAL,seed_hex TEXT, UNIQUE(cohort,take_id));
CREATE TABLE runs(sha TEXT REFERENCES sources,mode TEXT,trace TEXT,job INTEGER,
 PRIMARY KEY(sha,mode)) WITHOUT ROWID;
CREATE TABLE slots(sha TEXT,mode TEXT,slot INTEGER,zoom REAL,available INTEGER,reason TEXT,
 prep_s REAL,infer_s REAL,total_b_s REAL,PRIMARY KEY(sha,mode,slot),
 FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE states(sha TEXT,mode TEXT,tick INTEGER,t_s REAL,status TEXT,vote TEXT,
 true_e REAL,true_n REAL,true_u REAL,true_ve REAL,true_vn REAL,true_vu REAL,
 e REAL,north REAL,up REAL,ve REAL,vn REAL,vu REAL,along_m REAL,horizontal_m REAL,
 vertical_m REAL,speed_mps REAL,PRIMARY KEY(sha,mode,tick),
 FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE draws(sha TEXT,mode TEXT,draw INTEGER,early INTEGER,late INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(sha,mode,draw),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE VIEW optical AS SELECT * FROM sources JOIN states USING(sha);
CREATE VIEW radio AS SELECT * FROM sources JOIN draws USING(sha);
"""


def frames(control,data,mode):
    if data['cameras']!=control['cameras']:
        raise ValueError('changed nominal cameras')
    seen={}
    for ref,r in zip(control['samples'],data['samples'],strict=True):
        s=r['slot']
        if (s!=ref['slot'] or s in seen or not 0<=s<480 or r['views'][0]!=ref['views'][0]
                or not r['available'] and (r['views'][1] or mode!='blind')):
            raise ValueError('different input, duplicate slot or invalid detection')
        cost=(None,None,None)
        if mode!='trim':
            if r['zoom']!=zoom.magnification(s):
                raise ValueError('zoom profile changed')
            cost=tuple(r['seconds_b'])
            if len(cost)!=3 or not np.isfinite(cost).all() or min(cost)<0. or sum(cost[:2])>cost[2]+1.e-6:
                raise ValueError('invalid timing')
        seen[s]=(int(r['available']),'ready' if r['available'] else 'unregistered',*cost)
    if not seen or min(seen)!=0:
        raise ValueError('missing calibration frame')
    for s in range(480):
        scale=1. if mode=='trim' else zoom.magnification(s)
        yield (s,scale,*seen.get(s,(0,'no_image',None,None,None)))


def score(db,src,key,mode,job,file,trace,ref):
    if digest(file)!=trace:
        raise ValueError('changed detector output')
    data=json.loads(file.read_bytes())
    m=data['summary']
    if (m['mode']!=mode or m['profile']!='Guarded 811' or
         (m['shot'],m['sky'])!=(ref['summary']['shot'],ref['summary']['sky'])):
        raise ValueError('wrong condition')
    db.execute('INSERT INTO runs VALUES (?,?,?,?)',(key,mode,trace,job))
    db.executemany('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
                   ((key,mode,*s) for s in frames(ref,data,mode)))
    tracks=replay(data)
    fleet,start,actor,point,_=px.reference(m['shot'])
    def pos(t):
        return point(t+start)
    opt=selected(*tracks,fleet,start,actor)
    axis=px.pair.basis()[0]
    points=[(key,mode,*r[1:]) for r in states(0,opt,pos,axis)]
    radio=[(key,mode,*r) for r in compare(opt,actor,pos,axis)]
    if len(points)!=131 or len(radio)!=256:
        raise ValueError('missing output')
    if mode=='trim':
        old=src.execute("""SELECT tick,t_s,status,vote,along_m,vertical_m,speed_mps FROM states
                         WHERE sha=? AND mode='trim' ORDER BY tick""",(key,))
        for r,v in zip(points,old,strict=True):
            if r[2:6]!=v[:4]:
                raise ValueError('baseline vote changed')
            np.testing.assert_allclose(np.array([r[-4],r[-2],r[-1]],float),np.array(v[4:],float),
                                       equal_nan=True,rtol=0,atol=1e-6)
        prev=src.execute("SELECT * FROM draws WHERE sha=? AND mode='trim' ORDER BY draw",(key,))
        for r,v in zip(radio,prev,strict=True):
            if r[:5]!=v[:5] or r[7:]!=v[7:]:
                raise ValueError('control evidence changed')
            np.testing.assert_allclose(np.asarray(r[5:7],float),np.asarray(v[5:7],float),
                                       equal_nan=True,rtol=0,atol=1e-6)
    db.executemany('INSERT INTO states VALUES ('+','.join(['?']*22)+')',points)
    db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',radio)


def run(a,db,stop):
    db.executescript(DDL)
    src=sqlite3.connect(a.baseline.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM metadata')}
        plan=json.loads((a.campaign/'manifest.json').read_bytes())
        if (meta['study']!='camera_controls_v1' or meta['pilot'] or plan['study']!='digital_zoom_v1'
                or plan['fixed']!=identifier(meta['manifest'])
                or plan['code']!=digest(Path(zoom.__file__))
                or list(map(list,zoom.plan()))!=plan['plan']):
            raise ValueError('wrong experiment, code or baseline')
        db.executemany('INSERT INTO meta VALUES (?,?)',(('lineage',json.dumps(meta)),('plan',json.dumps(plan))))
        key_id=identifier(plan)
        for index,(shot,sky,mode) in enumerate(plan['plan'],1):
            stop()
            folder=a.campaign/f'job{index:03}'
            done=json.loads((folder/'complete.json').read_bytes())
            info=done['control']
            key=info['source']
            cell=src.execute('SELECT * FROM sources WHERE sha=?',(key,)).fetchone()
            expected=src.execute("SELECT trace_sha,job FROM runs WHERE sha=? AND mode='trim'",(key,)).fetchone()
            if (not cell or cell[3:5]!=(shot,sky) or done['job']!=index or done['plan']!=key_id
                    or info not in plan['controls'] or (info['trace'],info['job'])!=expected):
                raise ValueError('unmatched input or output')
            fixed=a.fixed/('job%03d'%info['job'])/'motion.json'
            if digest(fixed)!=info['trace']:
                raise ValueError('wrong fixed input')
            ref=json.loads(fixed.read_bytes())
            if (index-1)%3==0:
                db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',cell)
                score(db,src,key,'trim',info['job'],fixed,info['trace'],ref)
            score(db,src,key,mode,index,folder/'motion.json',done['trace'],ref)
            if index%3==0:
                db.commit()
                print('Verified',index,'of 45',flush=True)
        if db.execute('SELECT count(*) FROM runs').fetchone()!=(60,):
            raise ValueError('missing group')
    finally:
        src.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('fixed','baseline','campaign','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files=dict(code=Path(__file__),baseline=a.baseline,campaign=a.campaign/'manifest.json')
    for key in ('digital_zoom','analysis_export','moving_audit','live_group','live_group_audit',
                'queue_deadlines','pixel_audit','frozen_pairs','persistent_trials'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'zoom_audit_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
