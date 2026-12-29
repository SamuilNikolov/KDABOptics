"""Score a four-parameter registration against the frozen pixel perturbations."""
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
from .frozen_pairs import create
from .paired_models import image_signature
from .pixel_tracks import pixels
from .refresh_summary import quantile
from .reserve_protocol import digest
from .scale_challenge import CASES,SKIES,SLOTS,errors
from .scale_similarity import Similarity


def trial(db,src,source,base,stop):
    key=source['sha']
    if key!=image_signature(base):
        raise ValueError('changed recording')
    folder=base/'1'
    data=json.loads((folder/'capture.json').read_bytes())
    lens=lens_from_record(data,0,True)
    rows=src.execute('SELECT * FROM exposures WHERE sha=? ORDER BY slot,scenario',(key,))
    targets={(r['slot'],r['scenario']):r for r in rows}
    db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?)',tuple(source))
    for s,frame in pixels(folder,data['frames']):
        if s==0:
            solver=Similarity(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),lens.center)
        if s not in SLOTS:
            continue
        stop()
        for case in CASES:
            r=targets.pop((s,case))
            if not r['present']:
                raise ValueError('unexpected image')
            h=np.array(json.loads(r['transform']))
            sample=cv2.warpPerspective(frame,h,(lens.w,lens.h),flags=cv2.INTER_LINEAR)
            gray=cv2.cvtColor(sample,cv2.COLOR_BGR2GRAY)
            start=perf_counter()
            result=solver.estimate(gray)
            elapsed=perf_counter()-start
            out=worst=rms=None
            if result.transform is not None:
                out=json.dumps(result.transform.tolist(),allow_nan=False)
                worst,rms=errors(h,result.transform,(lens.w,lens.h))
            db.execute('INSERT INTO fits VALUES ('+','.join(['?']*13)+')',
                (key,s,case,result.reason,result.coarse,result.tracks,result.fit,
                 result.checked,result.within,out,worst,rms,elapsed))
    for (s,case),r in targets.items():
        if r['present']:
            raise ValueError('missing scheduled image')
        db.execute('INSERT INTO fits VALUES ('+','.join(['?']*13)+')',
                   (key,s,case,'no_image',*([None]*9)))
    if image_signature(base)!=key:
        raise ValueError('recording changed')


def process(a,db,stop):
    db.executescript("""
        CREATE TABLE sources(sha TEXT PRIMARY KEY,config TEXT,sky TEXT,job INTEGER,seed INTEGER,
                            cohort TEXT,calibration TEXT,UNIQUE(config,sky));
        CREATE TABLE fits(sha TEXT REFERENCES sources,slot INTEGER,scenario TEXT,status TEXT,coarse REAL,
           tracks INTEGER,inliers INTEGER,checked INTEGER,within_one INTEGER,transform TEXT,max_px REAL,
           rms_px REAL,seconds REAL,PRIMARY KEY(sha,slot,scenario)) WITHOUT ROWID;
        CREATE TABLE controls(sha TEXT REFERENCES sources,slot INTEGER,scenario TEXT,method TEXT,
           status TEXT,max_px REAL,PRIMARY KEY(sha,slot,scenario,method)) WITHOUT ROWID;
        CREATE VIEW paired AS SELECT * FROM fits JOIN sources USING(sha)
           JOIN controls USING(sha,slot,scenario);
    """)
    src=sqlite3.connect(a.parent.resolve().as_uri()+'?mode=ro',uri=True)
    src.row_factory=sqlite3.Row
    try:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        if (meta['study']!='scale_challenge_v1' or meta['settings']['opencv']!=cv2.__version__ or
                meta['hashes']['scale_challenge']!=digest(Path(__file__).with_name('scale_challenge.py'))):
            raise ValueError('wrong challenge or runtime')
        db.execute('INSERT INTO meta VALUES (?,?)',('parent',json.dumps(meta)))
        for source in src.execute('SELECT * FROM sources ORDER BY job'):
            stop()
            base=getattr(a,source['cohort'])/('{config}_{sky}_1'.format(**dict(source)))
            trial(db,src,source,base,stop)
            db.commit()
            print('Verified',source['config'],source['sky'],flush=True)
        db.executemany('INSERT INTO controls VALUES (?,?,?,?,?,?)',
                       src.execute('SELECT sha,slot,scenario,method,status,max_px FROM measurements'))
        if db.execute('SELECT count(*) FROM paired').fetchone()[0]!=3720:
            raise ValueError('unmatched opportunities')
    finally:
        src.close()


def summary(db):
    db.row_factory=sqlite3.Row
    for sky in ('all',*SKIES):
        for case in CASES:
            rows=list(db.execute("""SELECT f.*,g.max_px AS general,c.max_px AS center
                FROM fits f JOIN sources USING(sha)
                JOIN controls g USING(sha,slot,scenario) JOIN controls c USING(sha,slot,scenario)
                WHERE g.method='general' AND c.method='center' AND f.scenario=?
                AND (?='all' OR sky=?)""",(case,sky,sky)))
            good=[r['max_px'] for r in rows if r['max_px'] is not None]
            common=[r['max_px'] for r in rows if all(r[k] is not None for k in ('max_px','general','center'))]
            cost=[r['seconds']*1000 for r in rows if r['seconds'] is not None]
            yield dict(sky=sky,case=case,scheduled=len(rows),failed=len(rows)-len(good),
                valid=len(good),within_one=sum(x<=1. for x in good),over_three=sum(x>3. for x in good),
                shared=len(common),median_max_px=quantile(good,.50),p95_max_px=quantile(good,.95),
                shared_p95_max_px=quantile(common,.95),p50_fit_ms=quantile(cost,.50),
                p95_fit_ms=quantile(cost,.95),**{
                k+'_'+kind:sum((r[k] is not None and r[k]<=1.)!=
                      (r['max_px'] is not None and r['max_px']<=1.) and
                      ((r['max_px'] is not None and r['max_px']<=1.)==(kind=='gained')) for r in rows)
                for k in ('general','center') for kind in ('gained','lost')})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','original','new','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.csv.exists():
        p.error('new output required')
    cv2.setNumThreads(1)
    cv2.setRNGSeed(441)
    files={k:Path(__file__).with_name(k+'.py') for k in
           ('center_scale','scale_similarity','scale_challenge','similarity_audit','refresh_summary')}
    files.update(parent=a.parent)
    create(a,'similarity_audit_v1',files,lambda db,stop:process(a,db,stop))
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
