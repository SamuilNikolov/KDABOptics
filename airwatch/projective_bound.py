"""Ideal geometric fits on exact stencil correspondences, with no pixel inference."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import cv2
import numpy as np

from optics import lens_from_record
from .frozen_pairs import create
from .projective_replay import projection_change
from .refresh_summary import quantile
from .reserve_protocol import digest
from .scale_replay import inputs
from .scale_similarity import least_squares

MODES=('identity','scale','similarity','exact')


def grids(lens):
    def points(n):
        axes=[(np.arange(n)+.5)*.75*s/n+.125*s-.5 for s in (lens.w,lens.h)]
        return np.stack(np.meshgrid(*axes),axis=-1).reshape(-1,2)
    return points(3),points(14)


def project(h,xy):
    return cv2.perspectiveTransform(xy[None],h)[0]


def fit(lens,slot,x,q):
    h=projection_change(lens,slot)
    y=project(h,x)
    check=project(h,q)
    a=x-lens.center
    b=y-lens.center
    z=np.sum(a*b)/np.sum(a*a)
    scale=np.eye(3)*z
    scale[2,2]=1.
    scale[:2,2]=(1.-z)*lens.center
    for key,model in zip(MODES,(np.eye(3),scale,least_squares(x,y),h),strict=True):
        train=np.linalg.norm(project(model,x)-y,axis=1)
        test=np.linalg.norm(project(model,q)-check,axis=1)
        yield key,json.dumps(model.tolist()),float(np.sqrt(np.mean(train**2))),float(np.max(test)),float(np.sqrt(np.mean(test**2)))


def experiment(a,db,stop):
    db.executescript("""
    CREATE TABLE sources(sha TEXT PRIMARY KEY,config TEXT,sky TEXT,job INTEGER,seed_hex TEXT,
      trace TEXT,calibration TEXT);
    CREATE TABLE fits(sha TEXT REFERENCES sources,slot INTEGER,mode TEXT,transform TEXT,fit_rms_px REAL,
      max_px REAL,rms_px REAL,PRIMARY KEY(sha,slot,mode)) WITHOUT ROWID;
    """)
    _,cells=inputs(a.parent)
    for c in cells:
        stop()
        ref=a.fixed/('job%03d'%c['job'])/'motion.json'
        if digest(ref)!=c['trace']:
            raise ValueError('wrong reference')
        info=json.loads(ref.read_bytes())
        camera=dict(edge=info['summary']['edge'],cameras=info['cameras'])
        lens=lens_from_record(camera,1,True)
        db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?)',
            (c['sha'],c['config'],c['sky'],c['job'],c['seed_hex'],c['trace'],json.dumps(camera)))
        x,q=grids(lens)
        for slot in range(480):
            if slot%120==0:
                stop()
            db.executemany('INSERT INTO fits VALUES (?,?,?,?,?,?,?)',
                          ((c['sha'],slot,*r) for r in fit(lens,slot,x,q)))


def summary(db):
    for mode in MODES:
        for group in ['all',*[r[0] for r in db.execute('SELECT DISTINCT config FROM sources ORDER BY config')]]:
            rows=list(db.execute("""SELECT max_px,rms_px FROM fits JOIN sources USING(sha)
                WHERE mode=? AND (?='all' OR config=?)""",(mode,group,group)))
            if len(rows)!=(7200 if group=='all' else 1440):
                raise ValueError('incomplete sweep')
            worst,rms=map(list,zip(*rows))
            yield dict(config=group,mode=mode,scheduled=len(rows),within_one=sum(x<=1. for x in worst),
                       median_max_px=quantile(worst,.5),p95_max_px=quantile(worst,.95),
                       max_px=quantile(worst,1.),p95_rms_px=quantile(rms,.95))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','fixed','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if a.csv.exists():
        p.error('new output required')
    cv2.setNumThreads(1)
    files={k:Path(__file__).with_name(k+'.py') for k in
           ('projective_bound','projective_replay','scale_similarity','digital_zoom','refresh_summary')}
    files.update(parent=a.parent,optics=Path(__file__).resolve().parents[1]/'optics.py')
    create(a,'ideal_projection_v1',files,lambda db,stop:experiment(a,db,stop))
    db=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(summary(db))
    finally:
        db.close()
    with a.csv.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    main()
