"""Independent resampling schedules with known departures from centered zoom."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from time import perf_counter

import cv2
import numpy as np

from optics import lens_from_record
from .center_scale import CenterScale,matrix
from .frozen_pairs import create
from .paired_models import image_signature
from .pixel_tracks import pixels
from .reference_trials import projection
from .refresh_summary import quantile
from .register_frame import FixedCenter
from .reserve_protocol import identifier

SHOTS=('arrival','climb','departure','elevated','jet739','roll42')
SKIES=('backlight','three-decks')
METHODS=('center','general')
CASES=('matched','pivot','offset','roll','large')
SLOTS=tuple(range(15,480,15))
DDL="""
CREATE TABLE sources(sha TEXT PRIMARY KEY,config TEXT,sky TEXT,job INTEGER,seed INTEGER,
 cohort TEXT,calibration TEXT,UNIQUE(config,sky));
CREATE TABLE exposures(sha TEXT REFERENCES sources,slot INTEGER,scenario TEXT,scale REAL,
 transform TEXT,present INTEGER,PRIMARY KEY(sha,slot,scenario)) WITHOUT ROWID;
CREATE TABLE measurements(sha TEXT,slot INTEGER,scenario TEXT,method TEXT,status TEXT,
 transform TEXT,max_px REAL,rms_px REAL,seconds REAL,
 PRIMARY KEY(sha,slot,scenario,method),FOREIGN KEY(sha,slot,scenario) REFERENCES exposures) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM sources JOIN exposures USING(sha)
 JOIN measurements USING(sha,slot,scenario);
"""


def changes(center,seed):
    gen=np.random.default_rng(seed)
    for slot in SLOTS:
        z=float(gen.uniform(.94,1.28))
        dx,dy=gen.choice([-1.,1.],2)
        base=matrix(center,z)
        turn=np.vstack((cv2.getRotationMatrix2D(tuple(map(float,center)),.4*dx,z),[0.,0.,1.]))
        def offset(k):
            h=base.copy()
            h[:2,2]+=[2.*k*dx,k*dy]
            return h
        yield slot,z,dict(matched=base,pivot=matrix(center+[12.*dx,6.*dy],z),
                          offset=offset(1.),roll=turn,large=offset(3.))


def errors(reference,estimate,size):
    # Compare the two functions from nominal pixels to distorted pixels.
    x,y=np.meshgrid(*[np.linspace(.125*n,.875*n-1,3) for n in size])
    points=np.stack((x,y),axis=-1).reshape(1,-1,2)
    def apply(h):
        return cv2.perspectiveTransform(points,h)[0]
    residual=np.linalg.norm(apply(estimate)-apply(reference),axis=1)
    if not np.isfinite(residual).all():
        raise ValueError('invalid residual')
    return float(np.max(residual)),float(np.sqrt(np.mean(residual**2)))


def process(db,folder,key,seed,stop):
    data=json.loads((folder/'capture.json').read_bytes())
    lens=lens_from_record(data,0,True)
    reader=pixels(folder,data['frames'])
    try:
        s,initial=next(reader)
        if s!=0:
            raise ValueError('no calibration frame')
        ref=cv2.cvtColor(initial,cv2.COLOR_BGR2GRAY)
    finally:
        reader.close()
    first=CenterScale(ref,lens.center)
    second=FixedCenter(lens,ref)
    inverse=np.linalg.inv(projection(lens))
    def fit(image,mode):
        if mode=='center':
            state=first.measure(image)
            return state.status,None if state.scale is None else matrix(lens.center,state.scale)
        state=second.update(image)
        return state.status,None if state.lens is None else projection(state.lens)@inverse
    # Seek from the checked index instead of retaining a decoded clip in memory.
    index={s:(start,n) for s,start,n,_ in data['frames']}
    with (folder/'frames.mjpg').open('rb') as file:
        for slot,z,variants in changes(lens.center,seed):
            stop()
            if slot in index:
                start,n=index[slot]
                file.seek(start)
                original=cv2.imdecode(np.frombuffer(file.read(n),np.uint8),cv2.IMREAD_COLOR)
                if original is None or original.shape!=(lens.h,lens.w,3):
                    raise ValueError('bad input')
            for name,h in variants.items():
                pk=(key,slot,name)
                db.execute('INSERT INTO exposures VALUES (?,?,?,?,?,?)',
                           (*pk,z,json.dumps(h.tolist()),int(slot in index)))
                if slot in index:
                    image=cv2.warpPerspective(original,h,(lens.w,lens.h),flags=cv2.INTER_LINEAR)
                    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
                order=METHODS if (slot//15+CASES.index(name))%2 else METHODS[::-1]
                for mode in order:
                    delay=encoded=worst=rms=None
                    state='no_image'
                    if slot in index:
                        start=perf_counter()
                        state,estimate=fit(gray,mode)
                        delay=perf_counter()-start
                        if estimate is not None:
                            encoded=json.dumps(estimate.tolist(),allow_nan=False)
                            worst,rms=errors(h,estimate,(lens.w,lens.h))
                    db.execute('INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?)',
                               (*pk,mode,state,encoded,worst,rms,delay))


def run(a,db,stop):
    db.executescript(DDL)
    control=json.loads((a.fixed/'manifest.json').read_bytes())
    if control['study']!='fixed_controls_v1':
        raise ValueError('invalid source')
    tag=identifier(control)
    db.execute('INSERT INTO meta VALUES (?,?)',('settings',json.dumps(dict(
        master_seed=439000,shots=SHOTS,skies=SKIES,slots=SLOTS,opencv=cv2.__version__,
        numpy=np.__version__,schedule='uniform scale .94..1.28 and independent binary signs'))))
    for j,(config,sky,mode) in enumerate(control['plan'],1):
        if mode!='trim' or config not in SHOTS or sky not in SKIES:
            continue
        stop()
        info=json.loads((a.fixed/f'job{j:03}'/'complete.json').read_bytes())
        base=getattr(a,info['cohort'])/(config+'_'+sky+'_1')
        key=info['source']
        if info['job']!=j or info['plan']!=tag or key!=image_signature(base):
            raise ValueError('changed recording')
        seed=439000+j
        camera=json.loads((base/'1'/'capture.json').read_bytes())['cameras']['cam0']
        db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?)',
                   (key,config,sky,j,seed,info['cohort'],json.dumps(camera)))
        process(db,base/'1',key,seed,stop)
        if key!=image_signature(base):
            raise ValueError('input drift')
        db.commit()
        print('Verified',config,sky,flush=True)
    if db.execute('SELECT count(*) FROM measurements').fetchone()!=(12*31*5*2,):
        raise ValueError('incomplete grid')


def summary(db):
    db.row_factory=sqlite3.Row
    for sky in ('all',*SKIES):
        for case in CASES:
            for method in METHODS:
                rows=list(db.execute("""SELECT a.*,b.max_px AS other FROM results a
                    JOIN measurements b ON a.sha=b.sha AND a.slot=b.slot AND a.scenario=b.scenario
                    AND a.method!=b.method WHERE a.scenario=? AND a.method=? AND (?='all' OR a.sky=?)""",
                    (case,method,sky,sky)))
                good=[r['max_px'] for r in rows if r['max_px'] is not None]
                shared=[r['max_px'] for r in rows if r['max_px'] is not None and r['other'] is not None]
                times=[1000*r['seconds'] for r in rows if r['seconds'] is not None]
                yield dict(sky=sky,case=case,method=method,scheduled=len(rows),missing=len(rows)-len(times),
                           failed=len(times)-len(good),valid=len(good),shared=len(shared),
                           within_one=sum(x<=1. for x in good),over_three=sum(x>3. for x in good),
                           median_max_px=quantile(good,.5),p95_max_px=quantile(good,.95),
                           shared_p95_max_px=quantile(shared,.95),p95_fit_ms=quantile(times,.95))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('fixed','original','new','output','csv'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.csv.exists():
        p.error('new CSV required')
    cv2.setNumThreads(1)
    cv2.setRNGSeed(439)
    files={k:Path(__file__).with_name(k+'.py') for k in
           ('scale_challenge','center_scale','register_frame','skyline_transfer','background_flow',
            'resection','reference_trials','refresh_summary','paired_models')}
    files.update(parent=a.fixed/'manifest.json',optics=Path(__file__).resolve().parents[1]/'optics.py')
    create(a,'scale_challenge_v1',files,lambda db,stop:run(a,db,stop))
    db=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(summary(db))
    finally:
        db.close()
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
