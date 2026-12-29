"""Paired contrast tests against a frozen offscreen rear-view search."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from time import perf_counter

import cv2
import numpy as np

from .anchor_comparison import write
from .field_scale import digest
from .frozen_pairs import create
from .rear_contrast import RULES,search
from .rear_match import error,template
from .rear_review import SEED,SCHEDULE,images
from .rear_study import CUTS,DDL
from .refresh_summary import quantile


def read(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True))


def run(a,db,stop):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.source) as source:
        meta={k:json.loads(v) for k,v in source.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (meta['study']!='rear_study_v1' or meta['settings']['opencv']!=cv2.__version__
                or any(meta['hashes'][k]!=hashes[k] for k in ('bhx','bbu','rear_review','rear_match'))):
            raise ValueError('different recording or detector')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
            ('conditions',json.dumps(dict(methods=RULES,cuts=CUTS,unit='pixels on a 480-wide frame')))])
        panels={(k,i):cv2.cvtColor(im,cv2.COLOR_BGR2GRAY) for k in SCHEDULE
                for i,im in images(getattr(a,k),k,stop)}
        ref=source.execute('SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?',SEED).fetchone()
        seed=template(panels[SEED],ref)
        outputs={}
        for key,gray in panels.items():
            if key!=SEED:
                stop()
                start=perf_counter()
                proposed=search(gray,seed)
                outputs[key]=(proposed,(perf_counter()-start)*1000.)
        for r in source.execute('SELECT * FROM frames ORDER BY source,frame'):
            key=r[:2]
            db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?,?)',
                       (*r[:-1],None if key==SEED else outputs[key][1]))
            if key==SEED:
                continue
            before=source.execute("""SELECT score,a,b,c,d FROM predictions
                    WHERE source=? AND frame=? AND method='combined'""",key).fetchone()
            for method,p in outputs[key][0].items():
                saved=(None,)*5 if p is None else (p.score,*p.coords())
                if method=='combined':
                    np.testing.assert_allclose(saved,before,rtol=0.,atol=1.e-6)
                why='no_pair' if p is None else 'uncertain' if r[3]!='both' else 'scored'
                errs=error(p.coords(),r[4:8]) if why=='scored' else (None,)*3
                db.execute('INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (*key,method,*saved,*errs,why))
    if db.execute('SELECT count(*) FROM predictions').fetchone()!=(47*len(RULES),):
        raise ValueError('incomplete grid')


def collect(db):
    db.row_factory=sqlite3.Row
    for k in SCHEDULE:
        def rows(method):
            return {r['frame']:r for r in db.execute(
                    'SELECT * FROM observations WHERE source=? AND method=? ORDER BY frame',(k,method))}
        reference=rows('combined')
        for method in RULES:
            candidate=rows(method)
            if reference.keys()!=candidate.keys():
                raise ValueError('missing pair')
            for cutoff in CUTS:
                def good(row):
                    return row['score'] is not None and row['score']>=cutoff
                def hits(data,limit):
                    return {i for i,r in data.items() if r['reason']=='scored' and good(r)
                            and r['relative']<=limit}
                yes=hits(candidate,.10)
                old=hits(reference,.10)
                scored=[r for r in candidate.values() if r['reason']=='scored' and good(r)]
                n=sum(r['review']=='both' for r in candidate.values())
                yield dict(source=k,method=method,cutoff=cutoff,scheduled=len(candidate),visible=n,
                    uncertain=len(candidate)-n,withheld_visible=n-len(scored),
                    issued_uncertain=sum(r['review']!='both' and good(r) for r in candidate.values()),
                    within05=len(hits(candidate,.05)),within10=len(yes),within15=len(hits(candidate,.15)),
                    added10=len(yes-old),lost10=len(old-yes),outside10=len(scored)-len(yes),
                    median_relative=quantile([r['relative'] for r in scored],.50),
                    all_search_ms_median=quantile([r['search_ms'] for r in candidate.values()],.50))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','bhx','bbu','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    files={k:getattr(a,k) for k in ('source','bhx','bbu')}
    for k in ('rear_contrast','rear_contrast_study','rear_review','rear_study','rear_match',
              'refresh_summary','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'rear_contrast_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
