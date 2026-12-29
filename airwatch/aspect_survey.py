"""Preflight stereo geometry on known downwind circuits before a pixel experiment."""
import argparse
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from flight import Fleet,ROOT,runways
from optics import Lens,axes
from .anchor_comparison import write
from .frozen_pairs import create
from .pair_motion import intersect
from .pixel_capture import stations

ACTORS=('A320neo','B739','C172P','DA42','DA62')
ASPECTS=('broadside','receding')
BASES=('cross','along')
DDL="""
CREATE TABLE views(id INTEGER PRIMARY KEY,aircraft TEXT,aspect TEXT,baseline TEXT,start_s REAL,
 camera_a TEXT,camera_b TEXT,UNIQUE(aircraft,aspect,baseline));
CREATE TABLE geometry(id INTEGER REFERENCES views,slot INTEGER,distance_m REAL,radial_mps REAL,
 speed_mps REAL,crossing_deg REAL,ax REAL,ay REAL,bx REAL,by_ REAL,visible INTEGER,valid INTEGER,
 east REAL,north REAL,up REAL,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE probes(id INTEGER,slot INTEGER,coordinate INTEGER,sign INTEGER,valid INTEGER,
 along_m REAL,vertical_m REAL,range_m REAL,PRIMARY KEY(id,slot,coordinate,sign),
 FOREIGN KEY(id,slot) REFERENCES geometry) WITHOUT ROWID;
"""


def design(eye,xyz):
    """Fixed aim. The projected reference point must fit inside the central 70%."""
    d=xyz-eye
    bearing=np.unwrap(np.arctan2(d[:,0],d[:,1]))
    elevation=np.arctan2(d[:,2],np.linalg.norm(d[:,:2],axis=1))
    heading,pitch=[round(float(np.rad2deg((a.min()+a.max())/2)),4) for a in (bearing,elevation)]
    heading=round(heading%360.,4)
    basis=axes(heading,pitch)
    view=d@basis.T
    if (view[:,0]<=0.).any():
        raise ValueError('not a single forward view')
    need=np.max(np.abs(view[:,1:]/view[:,:1])*[1.,16./9.])
    fov=max(4.,np.ceil(20*np.rad2deg(np.arctan(need/.70)))/10)
    if fov>78:
        raise ValueError('too wide')
    spec=dict(eye=eye.tolist(),heading=heading,pitch=pitch,fov=float(fov))
    lens=Lens(None,dict(size=(1280,720),principal_px=(639.5,359.5),fit=1,projection=1,k=[0]*4,fov=fov))
    lens.eye=eye.copy()
    lens.R=basis
    return spec,lens


def times(fleet,actor,aspect,eye):
    lo=fleet.event(actor,'downwind')
    hi=fleet.event(actor,'base')
    while hi<=lo:
        hi+=fleet.info[actor]['period']
    if aspect=='broadside':
        t=np.arange(lo,hi,.04)
        r=fleet.at(t)[actor][:,:3]-eye
        best=t[np.argmin(np.linalg.norm(r,axis=1))]
        start=max(lo,best-8.)
    else:
        start=hi-18.
    if not lo<=start<hi-16.:
        raise ValueError('insufficient time')
    return round(float(start),3)


def stats(x):
    return round(float(np.median(x)),5) if len(x) else None


def one(db,idx,actor,aspect,baseline,start,xyz,velocity,eye,other,along):
    (sa,a),(sb,b)=[design(p,xyz) for p in (eye,other)]
    qa,va=a.project(xyz)
    qb,vb=b.project(xyz)
    visible=va&vb
    for q in (qa,qb):
        if np.any(abs(q-[639.5,359.5])>[448.01,252.01]):
            raise ValueError('unexpected projected margins')
    u,v=a.rays(qa)[0],b.rays(qb)[0]
    match=intersect(eye,u,other,v)
    valid=visible&match.valid
    angle=np.rad2deg(np.arcsin(match.sine))
    if valid.any():
        np.testing.assert_allclose(match.midpoint[valid],xyz[valid],rtol=0,atol=.002)
    distance=np.linalg.norm(xyz-eye,axis=1)
    radial=(u*velocity).sum(1)
    speed=velocity@along
    if (speed<8.).any():
        raise ValueError('wrong axis for downwind flight')
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?)',(idx,actor,aspect,baseline,start,
                                                          json.dumps(sa),json.dumps(sb)))
    db.executemany('INSERT INTO geometry VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
         ((idx,j,float(distance[j]),float(radial[j]),float(speed[j]),float(angle[j]),*map(float,qa[j]),
           *map(float,qb[j]),int(visible[j]),int(valid[j]),*map(float,xyz[j])) for j in range(len(xyz))))
    errors=[]
    for k in range(4):
        for s in (-1,1):
            aa,bb=qa.copy(),qb.copy()
            (aa if k<2 else bb)[:,k%2]+=.5*s
            ra,inside_a=a.rays(aa)
            rb,inside_b=b.rays(bb)
            tri=intersect(eye,ra,other,rb)
            ok=valid&tri.valid&inside_a&inside_b
            e=tri.midpoint-xyz
            vec=np.column_stack([e@along,e[:,2],np.linalg.norm(tri.midpoint-eye,axis=1)-distance])
            vec[~ok]=np.nan
            errors.extend(vec[ok])
            db.executemany('INSERT INTO probes VALUES (?,?,?,?,?,?,?,?)',
                  ((idx,j,k,s,int(good),*map(float,err)) for j,(good,err) in enumerate(zip(ok,vec,strict=True))))
    e=np.abs(np.asarray(errors,float).reshape(-1,3))
    return dict(aircraft=actor,aspect=aspect,baseline=baseline,slots=len(xyz),visible=int(visible.sum()),
        eligible=int(valid.sum()),range_m=stats(distance),radial_mps=stats(radial),speed_mps=stats(speed),
        minimum_deg=round(float(angle.min()),5),median_deg=stats(angle),a_fov_deg=sa['fov'],b_fov_deg=sb['fov'],
        scheduled_probes=len(xyz)*8,paired_probes=len(e),median_abs_along_m=stats(e[:,0]),
        median_abs_vertical_m=stats(e[:,1]),median_abs_range_m=stats(e[:,2]),
        p95_abs_along_m=round(float(np.quantile(e[:,0],.95)),5) if len(e) else None,
        p95_abs_range_m=round(float(np.quantile(e[:,2],.95)),5) if len(e) else None)


def survey(db,stop):
    db.executescript(DDL)
    fleet=Fleet()
    eye,cross=stations()
    axis=-np.array([*runways['07L'][1][:2],0.])
    axis/=np.linalg.norm(axis)
    idx=0
    for actor in ACTORS:
        for aspect in ASPECTS:
            stop()
            start=times(fleet,actor,aspect,eye)
            t=start+np.arange(480)/30.
            xyz=fleet.at(t)[actor][:,:3]
            velocity=(fleet.at(t+.05)[actor][:,:3]-fleet.at(t-.05)[actor][:,:3])/.1
            for name,other in zip(BASES,(cross,eye+250*axis),strict=True):
                idx+=1
                yield one(db,idx,actor,aspect,name,start,xyz,velocity,eye,other,axis)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('summary',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.summary.exists() or a.summary.suffix!='.csv':
        p.error('fresh CSV required')
    files=dict(code=Path(__file__),config=ROOT/'Data/circuits.json')
    for key in ACTORS:
        files[key]=ROOT/f'Data/Circuits/{key}.bin'
    for key in ('optics','flight','sitegeo'):
        files[key]=ROOT/(key+'.py')
    for key in ('pixel_capture','pair_motion','frozen_pairs'):
        files[key]=Path(__file__).with_name(key+'.py')
    out=[]
    create(a,'aspect_survey_v1',files,lambda db,stop:out.extend(survey(db,stop)))
    write(a.summary,out)
    print('Planned',len(out),'views')


if __name__=='__main__':
    main()
