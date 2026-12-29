"""Analytical stereo rays during KDAB turns, independent of the image benchmarks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import zlib

import numpy as np

from flight import Fleet, sample
from optics import Lens, axes
from sitegeo import ROOT
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .pair_motion import intersect
from .pair_trials import basis
from .pixel_capture import stations
from .turn_fit import FITS, FPS, REASONS, course, fit, scores, wrapped

SEED=471063
N=6
T=np.arange(601)/FPS-12.
SLOTS=np.arange(120,len(T),3)
VIEWS={'tele_hd':(1920,1080,24.,1),'tele_uhd':(3840,2160,24.,1),
       'wide_hd':(1920,1080,60.,1),'wide_uhd':(3840,2160,60.,1),
       'fish':(2160,2160,150.,0)}
# Pixel sd per axis, B exposure age in seconds, B offset in degrees, missing fraction.
CONDITIONS={'ideal':(0.,0.,0.,0.),'pixel':(.5,0.,0.,0.),
            'age20':(.5,.02,0.,0.),'yaw01':(.5,0.,.01,0.),'drop':(.5,0.,0.,.1)}
FIELDS=('position_m','speed_mps','up_m','climb_mps','track_deg','lag_s','runway_deg')
DDL="""
CREATE TABLE turns(id INTEGER PRIMARY KEY,aircraft TEXT,segment TEXT,start_s REAL,
 center_s REAL,duration_s REAL,seed INTEGER,truth BLOB,rate BLOB,cameras TEXT,
 UNIQUE(aircraft,segment));
CREATE TABLE observations(id INTEGER REFERENCES turns,view TEXT,condition TEXT,
 points BLOB,reason BLOB,PRIMARY KEY(id,view,condition)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,view TEXT,condition TEXT,method TEXT,state BLOB,
 status BLOB,samples BLOB,p90 BLOB,metrics BLOB,PRIMARY KEY(id,view,condition,method),
 FOREIGN KEY(id,view,condition) REFERENCES observations) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM trials JOIN turns USING(id);
"""


def pack(x,dtype='<f4'):
    return zlib.compress(np.asarray(x,dtype=dtype).tobytes(),1)


def unpack(x,shape,dtype='<f4'):
    return np.frombuffer(zlib.decompress(x),dtype=dtype).reshape(shape)


def aim(eye,center):
    x,y,z=center-eye
    return (float(np.degrees(np.arctan2(x,y))),float(np.degrees(np.arctan2(z,np.hypot(x,y)))))


def lens(eye,pose,view):
    w,h,fov,model=VIEWS[view]
    l=Lens(None,dict(size=[w,h],projection=model,fit=1 if model else 0,
                     principal_px=[(w-1.)/2.,(h-1.)/2.],fov=fov,k=[0.]*4))
    l.eye=eye
    l.R=axes(*pose)
    return l


def exposures(eyes,poses,view,condition,realizations,errors,loss):
    sigma,age,bias,missing=CONDITIONS[condition]
    rays=[]
    visible=[]
    for j,(eye,pose) in enumerate(zip(eyes,poses,strict=True)):
        nominal=lens(eye,pose,view)
        actual=lens(eye,(pose[0]+bias,pose[1]),view) if j else nominal
        uv,inside=actual.project(realizations[age if j else 0.])
        pixels=uv+sigma*errors[j]
        ray,usable=nominal.rays(pixels)
        in_rect=np.all((pixels>=-.5)&(pixels<[nominal.w-.5,nominal.h-.5]),axis=-1)
        visible.append(inside & usable & in_rect)
        rays.append(ray)
    hit=intersect(eyes[0],rays[0],eyes[1],rays[1])
    status=np.select([~(visible[0]&visible[1]),loss<missing,~hit.valid],[1,2,3],default=0)
    return np.where((status==0)[...,None],hit.midpoint,np.nan),status


def trajectory(fleet,aircraft,segment):
    info=fleet.info[aircraft]
    first,last=('crosswind','downwind') if segment=='outbound' else ('base','final')
    start=info['events'][first]
    end=info['events'][last]
    center=(start+end)*.5
    if start>center+T.min() or center+T.max()>end:
        raise ValueError('window extends outside turn')
    def position(t):
        return sample(fleet.tracks[aircraft],center+t)[:,:3]
    q=T[SLOTS]
    def v(t):
        return (position(t+.05)-position(t-.05))/.1
    truth=np.stack((position(q),v(q)),axis=1)
    rate=wrapped(course(v(q+.25))-course(v(q-.25)))/.5
    realizations={age:position(T-age) for age in (0.,.02)}
    return start,center,end-start,truth,rate,realizations


def replay(db,stop):
    db.executescript(DDL)
    eyes=stations('elevated')
    heading=float(course(basis()[0]))
    settings=dict(seed=SEED,draws=N,fps=FPS,slots=SLOTS.tolist(),times_s=T.tolist(),views=VIEWS,
              conditions=CONDITIONS,methods=FITS,runway_deg=heading,point_codes=['ok','outside','lost','invalid'],
              outcomes=REASONS,metrics=FIELDS,encoding='zlib C order, float32 except status, samples and reason uint8')
    db.execute('INSERT INTO meta VALUES (?,?)',('settings',json.dumps(settings)))
    fleet=Fleet()
    idx=0
    for aircraft in sorted(fleet.tracks):
        for segment in ('outbound','inbound'):
            idx+=1
            start,mid,duration,truth,rate,points=trajectory(fleet,aircraft,segment)
            poses=[aim(eye,points[0.][12*FPS]) for eye in eyes]
            cameras=dict(eyes=np.asarray(eyes).tolist(),poses=poses)
            db.execute('INSERT INTO turns VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (idx,aircraft,segment,start,mid,duration,SEED+idx,pack(truth),pack(rate),json.dumps(cameras)))
            rng=np.random.default_rng(SEED+idx)
            noise=rng.normal(size=(2,N,len(T),2))
            loss=rng.random((N,len(T)))
            for view in VIEWS:
                stop()
                for condition in CONDITIONS:
                    key=idx,view,condition
                    x,reason=exposures(eyes,poses,view,condition,points,noise,loss)
                    db.execute('INSERT INTO observations VALUES (?,?,?,?,?)',(*key,pack(x),pack(reason,'u1')))
                    for name in FITS:
                        y=fit(x,SLOTS,name)
                        metrics=scores(y.state,truth,rate,heading)
                        if (not np.array_equal(np.isfinite(metrics[:,:,0]),y.status==0)
                                or np.isinf(metrics).any()):
                            raise ValueError('invalid error grid')
                        db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?)',
                            (*key,name,pack(y.state),pack(y.status,'u1'),pack(y.samples,'u1'),
                             pack(y.p90_m),pack(metrics)))
            db.commit()
            print('Reconstructed turn',idx,'of 10',flush=True)
    if db.execute('SELECT count(*) FROM trials').fetchone()!=(1250,):
        raise ValueError('incomplete experiment')


def collect(db):
    for view in VIEWS:
        for condition in CONDITIONS:
            # Ideal has no stochastic variation. Keep just one copy per turn.
            draws=1 if condition=='ideal' else N
            data,flags=[],[]
            for method in FITS:
                rows=list(db.execute("""SELECT id,metrics,status FROM trials WHERE
                      view=? AND condition=? AND method=? ORDER BY id""",(view,condition,method)))
                if [r[0] for r in rows]!=list(range(1,11)):
                    raise ValueError('unmatched turns')
                data.append([unpack(r[1],(N,len(SLOTS),len(FIELDS)))[:draws] for r in rows])
                flags.append([unpack(r[2],(N,len(SLOTS)),'u1')[:draws] for r in rows])
            values=np.array(data,float)
            valid=np.array(flags)
            common=np.isfinite(values[...,4]).all(0)
            groups={'all':list(range(10)),'outbound':list(range(0,10,2)),'inbound':list(range(1,10,2))}
            for i,aircraft in db.execute('SELECT id,aircraft FROM turns ORDER BY id'):
                groups.setdefault(aircraft,[]).append(i-1)
            for group,indices in groups.items():
                paired=common[indices]
                for j,name in enumerate(FITS):
                    status=valid[j,indices]
                    x=values[j,indices]
                    row=dict(view=view,condition=condition,group=group,method=name,turns=len(indices),
                            draws=draws,scheduled=status.size,common=int(paired.sum()),
                            **{r:int((status==k).sum()) for k,r in enumerate(REASONS)})
                    for arm,eligible in (('all',np.isfinite(x[...,4])),('paired',paired)):
                        selected=x[eligible]
                        row[arm+'_angles']=len(selected)
                        row[arm+'_within5']=int((np.abs(selected[:,4])<5.).sum())
                        for k,field in enumerate(FIELDS):
                            a=selected[:,k]
                            a=a[np.isfinite(a)]
                            if field=='lag_s':
                                row[arm+'_lag_n']=len(a)
                                stat=np.median(a) if len(a) else None
                            else:
                                stat=np.abs(a).mean() if len(a) else None
                            row[arm+'_'+field]=round(float(stat),5) if len(a) else None
                        row[arm+'_p95_deg']=round(float(np.quantile(np.abs(selected[:,4]),.95)),5) if len(selected) else None
                    yield row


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
           ('turn_study','turn_fit','pair_trials','pair_motion','pixel_capture','anchor_comparison','frozen_pairs')}
    for k in ('flight','optics','sitegeo'):
        files[k]=ROOT/(k+'.py')
    files['circuits']=ROOT/'Data/circuits.json'
    for key in json.loads(files['circuits'].read_bytes())['tracks']:
        files[key]=ROOT/'Data/Circuits'/(key+'.bin')
    create(a,'turn_study_v1',files,lambda db,stop:replay(db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
