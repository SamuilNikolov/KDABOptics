"""Measure real-video landmark scale error before and after local center refinement."""
import json
from time import perf_counter_ns

import cv2
import numpy as np

from .distinct_study import read
from .exit_centers import MODES,STEPS,refine,scale_errors
from .peak_capture import stream
from .trial_archive import execute,inherit,meta

DDL="""
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,confirmed INTEGER,reason TEXT,
 PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE outputs(source TEXT,frame INTEGER,mode TEXT,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 left_state TEXT,right_state TEXT,elapsed_ms REAL,PRIMARY KEY(source,frame,mode),
 FOREIGN KEY(source,frame) REFERENCES frames) WITHOUT ROWID;
CREATE TABLE scores(source TEXT,frame INTEGER,mode TEXT,reference_px REAL,measured_px REAL,
 spacing_pct REAL,inverse_pct REAL,center_pct REAL,worst_pct REAL,
 PRIMARY KEY(source,frame,mode),FOREIGN KEY(source,frame,mode) REFERENCES outputs) WITHOUT ROWID;
"""


def freeze(a,db,stop,peaks,choices,name):
    frames={i:(t,n) for i,t,n in peaks.execute(
        'SELECT frame,t_s,n FROM exposures WHERE source=?',(name,))}
    inputs={i:tuple(r) for i,*r in peaks.execute("""SELECT frame,x1,y1,x2,y2 FROM candidates
            WHERE source=? AND rank=1""",(name,))}
    selected={i:(rank,reason) for i,rank,reason in choices.execute("""SELECT frame,rank,reason
              FROM decisions WHERE source=? AND mode='winner_confirm'""",(name,))}
    for ordinal,(i,t,img) in enumerate(stream(getattr(a,name),name,stop)):
        recorded,n=frames.pop(i)
        rank,reason=selected.pop(i)
        if abs(t-recorded)>1.e-7 or rank not in (None,1) or (n>0)!=(i in inputs):
            raise ValueError('different exposure or tracker choice')
        db.execute('INSERT INTO frames VALUES (?,?,?,?,?)',(name,i,t,int(rank==1),reason))
        if not n:
            continue
        initial=inputs.pop(i)
        # Rotate execution order. Every method receives the same unmodified rank-one pair.
        start=ordinal%len(MODES)
        for mode in MODES[start:]+MODES[:start]:
            tic=perf_counter_ns()
            xy,states=refine(img,initial,mode)
            elapsed=(perf_counter_ns()-tic)*1.e-6
            db.execute('INSERT INTO outputs VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (name,i,mode,*xy,*states,elapsed))
    if frames or inputs or selected:
        raise ValueError('incomplete replay')


def mean(x):
    return round(float(np.mean(x)),5) if x else None


def percentile(x,q):
    return round(float(np.quantile(x,q)),5) if x else None


def collect(db,name,confirmed):
    keep={i for i,c in db.execute('SELECT frame,confirmed FROM frames WHERE source=?',(name,))
          if not confirmed or c}
    for mode in MODES:
        values={i:r for i,*r in db.execute("""SELECT frame,spacing_pct,inverse_pct,center_pct,worst_pct
                    FROM scores WHERE source=? AND mode=?""",(name,mode)) if i in keep}
        if mode=='original':
            original=values
            base={i for i,r in values.items() if r[3]<=10.}
        if values.keys()!=original.keys():
            raise ValueError('refinement changed availability')
        correct={i for i,r in values.items() if r[3]<=10.}
        costs=[t for t, in db.execute('SELECT elapsed_ms FROM outputs WHERE source=? AND mode=?',(name,mode))]
        adjusted=[r for i,r in values.items() if i in base]
        ref=[original[i] for i in values if i in base]
        yield dict(source=name,selection='confirmed' if confirmed else 'winner',mode=mode,
            evaluations=len(costs),p50_ms=percentile(costs,.5),p95_ms=percentile(costs,.95),
            scorable=19,issued=len(values),withheld=19-len(values),correct=len(correct),
            gained=len(correct-base),lost=len(base-correct),
            uncertain_issued=sum(i in keep for i, in db.execute(
                "SELECT frame FROM reviews WHERE source=? AND review!='both'",(name,))),
            endpoint5=sum(r[3]<=5. for r in values.values()),
            scale5=sum(abs(r[0])<=5. for r in values.values()),
            scale5_wrong=sum(abs(r[0])<=5. and r[3]>10. for r in values.values()),
            spacing_bias_pct=mean([r[0] for r in values.values()]),
            spacing_mae_pct=mean([abs(r[0]) for r in values.values()]),
            spacing_p95_pct=percentile([abs(r[0]) for r in values.values()],.95),
            inverse_mae_pct=mean([abs(r[1]) for r in values.values()]),
            inverse_p95_pct=percentile([abs(r[1]) for r in values.values()],.95),
            center_mae_pct=mean([r[2] for r in values.values()]),
            baseline_correct=len(base),baseline_subset_mae_pct=mean([abs(r[0]) for r in adjusted]),
            baseline_subset_inverse_mae_pct=mean([abs(r[1]) for r in adjusted]),
            subset_improved=sum(abs(r[0])<abs(b[0])-1.e-8 for r,b in zip(adjusted,ref,strict=True)),
            subset_worse=sum(abs(r[0])>abs(b[0])+1.e-8 for r,b in zip(adjusted,ref,strict=True)))


def run(a,db,stop,rows):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.peaks) as peaks,read(a.choices) as choices:
        config=dict(modes=MODES,step=STEPS,threads=1,opencv=cv2.__version__,numpy=np.__version__)
        parent=inherit(db,peaks,'peak_capture_v1',config,('source','bhx','bbu','peak_capture','rear_review'))
        prior=meta(choices)
        if (prior['study']!='peak_study_v1' or prior['hashes']['peaks']!=meta(db)['hashes']['peaks']
                or prior['hashes']['source']!=parent['hashes']['source']
                or parent['settings']['opencv']!=cv2.__version__):
            raise ValueError('different input or candidate set')
        db.execute("INSERT INTO meta VALUES ('tracker',?)",(json.dumps(prior),))
        for name in ('bhx','bbu'):
            freeze(a,db,stop,peaks,choices,name)
            db.commit()
    # Freeze all refinements before opening the review table.
    db.execute("""CREATE TABLE reviews(source TEXT,frame INTEGER,review TEXT,
          PRIMARY KEY(source,frame),FOREIGN KEY(source,frame) REFERENCES frames) WITHOUT ROWID""")
    with read(a.source) as src:
        for name in ('bhx','bbu'):
            stop()
            for i,status,*xy in src.execute("""SELECT frame,review,x1,y1,x2,y2 FROM frames
                     WHERE source=? AND review!='seed' ORDER BY frame""",(name,)):
                db.execute('INSERT INTO reviews VALUES (?,?,?)',(name,i,status))
                if status!='both':
                    continue
                for mode,*out in db.execute("""SELECT mode,x1,y1,x2,y2 FROM outputs
                                               WHERE source=? AND frame=?""",(name,i)):
                    db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?)',
                               (name,i,mode,*scale_errors(out,xy)))
            for confirmed in (False,True):
                rows.extend(collect(db,name,confirmed))
    if (db.execute('SELECT count(*) FROM frames').fetchone()!=(829,)
            or db.execute('SELECT count(*) FROM reviews').fetchone()!=(47,)
            or db.execute('SELECT count(*) FROM scores').fetchone()!=(38*len(MODES),)):
        raise ValueError('missing image or landmark')


if __name__=='__main__':
    execute(__doc__,'exit_refinement_v1',('source','peaks','choices','bhx','bbu'),
            ('exit_study','exit_centers','peak_capture','rear_review','pass_checks'),run)
