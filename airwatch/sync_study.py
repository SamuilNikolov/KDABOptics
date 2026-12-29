"""Blind relative clock and yaw calibration on a disjoint prefix of KDAB turn sightlines."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from flight import Fleet, sample
from sitegeo import ROOT
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .pair_trials import basis
from .pixel_capture import stations
from .turn_fit import FPS, REASONS, course, fit, scores
from .turn_study import FIELDS, N, SEED, T, VIEWS, aim, lens, pack, trajectory, unpack
from .turn_sync import Correction, equations, estimate, points

VIEW='tele_uhd'
SIGMA=.5
TRAIN=238
TEST=np.arange(360,598,3)
# Delay (s), clockwise yaw bias (degrees), probability of losing a pair.
CASES={'clean':(0.,0.,0.),'late':(.02,0.,0.),'early':(-.02,0.,0.),
       'yaw':(0.,.01,0.),'both':(.02,.01,0.),'opposed':(.02,-.01,0.),
       'drop':(.02,.01,.1)}
RULES=('raw','time','joint','pool_time','pool_joint','known')
DDL="""
CREATE TABLE turns(id INTEGER PRIMARY KEY,aircraft TEXT,leg TEXT,mid_s REAL,seed INTEGER,
 cameras TEXT,truth BLOB,rate BLOB,UNIQUE(aircraft,leg));
CREATE TABLE inputs(id INTEGER REFERENCES turns,scenario TEXT,draw INTEGER,rays BLOB,
 missing BLOB,eq BLOB,n INTEGER,PRIMARY KEY(id,scenario,draw)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,scenario TEXT,draw INTEGER,method TEXT,donors TEXT,
 n INTEGER,reason TEXT,age_s REAL,heading_deg REAL,proposed_s REAL,proposed_deg REAL,
 age_se_s REAL,heading_se_deg REAL,coupling REAL,point_codes BLOB,states BLOB,flags BLOB,metrics BLOB,
 PRIMARY KEY(id,scenario,draw,method),FOREIGN KEY(id,scenario,draw) REFERENCES inputs) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM turns JOIN trials USING(id);
"""


def observe(eyes,poses,xyz,noise,loss,case):
    age,bias,missing=CASES[case]
    rays=[]
    codes=[]
    for j,(eye,pose) in enumerate(zip(eyes,poses,strict=True)):
        nominal=lens(eye,pose,VIEW)
        actual=lens(eye,(pose[0]+bias,pose[1]),VIEW) if j else nominal
        pix,inside=actual.project(xyz[age if j else 0.])
        measured=pix+SIGMA*noise[j]
        ray,ok=nominal.rays(measured)
        inside_rect=np.all((measured>=-.5)&(measured<[nominal.w-.5,nominal.h-.5]),axis=-1)
        reason=np.select([~(inside&ok&inside_rect),loss<missing],[1,2],default=0)
        rays.append(np.where((reason==0)[...,None],ray,np.nan))
        codes.append(reason)
    return np.stack(rays,axis=1),np.stack(codes,axis=1)


def inputs(db,stop):
    eyes=stations('elevated')
    fleet=Fleet()
    items={}
    for aircraft in sorted(fleet.tracks):
        for leg in ('outbound','inbound'):
            stop()
            k=len(items)+1
            _,mid,_,truth,rate,xyz=trajectory(fleet,aircraft,leg)
            xyz[-.02]=sample(fleet.tracks[aircraft],mid+T+.02)[:,:3]
            poses=[aim(eye,xyz[0.][12*FPS]) for eye in eyes]
            camera=dict(eyes=np.asarray(eyes).tolist(),poses=poses)
            idx=(TEST-120)//3
            items[k]=(aircraft,truth[idx],rate[idx])
            db.execute('INSERT INTO turns VALUES (?,?,?,?,?,?,?,?)',
                    (k,aircraft,leg,mid,SEED+k,json.dumps(camera),pack(truth[idx]),pack(rate[idx])))
            rng=np.random.default_rng(SEED+k)
            noise=rng.normal(size=(2,N,len(T),2))
            loss=rng.random((N,len(T)))
            for case in CASES:
                rays,codes=observe(eyes,poses,xyz,noise,loss,case)
                for draw,(r,c) in enumerate(zip(rays,codes,strict=True)):
                    rows=equations(eyes,*r[:,:TRAIN])
                    db.execute('INSERT INTO inputs VALUES (?,?,?,?,?,?,?)',
                        (k,case,draw,pack(r,'<f8'),pack(c,'u1'),pack(rows,'<f8'),len(rows)))
    return items


def corrections(k,groups,rows,case):
    # Pooled estimates use only calibration prefixes from other airframes.
    donors=[i for i in rows if groups[i]!=groups[k]]
    pooled=np.concatenate([rows[i] for i in donors],axis=0)
    yield 'raw',[],Correction(0,'baseline',0.,0.)
    for tag,source,ids in (('',rows[k],[k]),('pool_',pooled,donors)):
        yield tag+'time',ids,estimate(source,False)
        yield tag+'joint',ids,estimate(source,True)
    yield 'known',[],Correction(0,'oracle',*CASES[case][:2])


def replay(db,stop):
    db.executescript(DDL)
    eyes=stations('elevated')
    heading=float(course(basis()[0]))
    settings=dict(seed=SEED,draws=N,fps=FPS,test_slots=TEST.tolist(),train_end_exclusive=TRAIN,
                  heading_deg=heading,slots_s=T.tolist(),view=VIEWS[VIEW],sigma_px=SIGMA,cases=CASES,
                  methods=RULES,fit='curve4',observation=['ok','outside','loss'],
                  points=['ok','missing','geometry'],outcomes=REASONS,metrics=FIELDS)
    db.execute('INSERT INTO meta VALUES (?,?)',('settings',json.dumps(settings)))
    items=inputs(db,stop)
    groups={k:item[0] for k,item in items.items()}
    for case in CASES:
        for draw in range(N):
            stop()
            source=list(db.execute('SELECT id,eq,rays FROM inputs WHERE scenario=? AND draw=? ORDER BY id',
                                   (case,draw)))
            rows={k:unpack(eq,(-1,3),'<f8') for k,eq,_ in source}
            for k,_,buf in source:
                u,v=unpack(buf,(2,len(T),3),'<f8')[:,TRAIN:]
                estimates=list(corrections(k,groups,rows,case))
                if tuple(x[0] for x in estimates)!=RULES:
                    raise ValueError('changed method order')
                clouds,codes=zip(*(points(eyes,u,v,c) for _,_,c in estimates),strict=True)
                fit_result=fit(np.stack(clouds),TEST-TRAIN,'curve4')
                values=scores(fit_result.state,*items[k][1:],heading)
                for j,(name,donors,c) in enumerate(estimates):
                    if (np.isinf(values[j]).any() or not np.array_equal(
                            fit_result.status[j]==0,np.isfinite(values[j,:,0]))):
                        raise ValueError('bad estimate grid')
                    db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (k,case,draw,name,json.dumps(donors),*asdict(c).values(),pack(codes[j],'u1'),
                         pack(fit_result.state[j]),pack(fit_result.status[j],'u1'),pack(values[j])))
        print('Completed',case,flush=True)
        db.commit()
    if db.execute('SELECT count(*) FROM trials').fetchone()!=(2520,):
        raise ValueError('incomplete schedule')


def summarize(db):
    db.row_factory=sqlite3.Row
    for case,(age,yaw,_) in CASES.items():
        for group,legs in [('all',('outbound','inbound')),('outbound',('outbound',)),('inbound',('inbound',))]:
            keys=None
            for method in RULES:
                rows=[r for r in db.execute("""SELECT * FROM results WHERE scenario=? AND method=?
                                       ORDER BY id,draw""",(case,method)) if r['leg'] in legs]
                ids=[(r['id'],r['draw']) for r in rows]
                e=np.stack([unpack(r['metrics'],(len(TEST),len(FIELDS))) for r in rows]).astype(float)
                good=np.isfinite(e[:,:,0])
                if method=='raw':
                    keys=ids
                    ref=e
                    control=good
                if ids!=keys or len(ids)!=5*N*len(legs):
                    raise ValueError('unmatched turn')
                paired=control&good
                def mean(a):
                    x=np.asarray(a)
                    x=x[np.isfinite(x)]
                    return round(float(np.abs(x).mean()),6) if len(x) else None
                def count(key):
                    return sum(r['reason']==key for r in rows)
                delays=np.array([r['age_s']-age for r in rows])*1000.
                angles=np.array([r['heading_deg']-yaw for r in rows])
                candidate=[i for i,r in enumerate(rows) if r['reason']=='accepted']
                after=e[paired][:,0]
                before=ref[paired][:,0]
                yield dict(scenario=case,group=group,method=method,turns=len(rows)//N,draws=N,
                    calibrations=len(rows),accepted=count('accepted'),short=count('short'),
                    rank=count('rank'),limit=count('limit'),age_ms=mean(delays),yaw_deg=mean(angles),
                    accepted_age_ms=mean(delays[candidate]),accepted_yaw_deg=mean(angles[candidate]),
                    scheduled=good.size,available=int(good.sum()),within5=int((e[:,:,0]<5.).sum()),
                    large=int((e[:,:,0]>=20.).sum()),position_m=mean(e[:,:,0]),speed_mps=mean(e[:,:,1]),
                    up_m=mean(e[:,:,2]),course_deg=mean(e[:,:,4]),paired=int(paired.sum()),
                    lost=int((control&~good).sum()),gained=int((~control&good).sum()),
                    paired_m=mean(after),baseline_m=mean(before),better=int((after<before).sum()),
                    harm5=int((after-before>=5.).sum()),help5=int((before-after>=5.).sum()))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('new files required')
    files={k:Path(__file__).with_name(k+'.py') for k in
        ('sync_study','turn_sync','turn_study','turn_fit','pair_trials','pair_motion',
         'pixel_capture','anchor_comparison','frozen_pairs')}
    for k in ('flight','optics','sitegeo'):
        files[k]=ROOT/(k+'.py')
    files['circuits']=ROOT/'Data/circuits.json'
    for key in json.loads(files['circuits'].read_bytes())['tracks']:
        files[key]=ROOT/'Data/Circuits'/(key+'.bin')
    create(a,'sync_study_v1',files,lambda db,stop:replay(db,stop))
    with read(a.output) as db:
        write(a.csv,list(summarize(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
