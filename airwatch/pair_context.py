"""Screen already reviewed nacelle proposals using the surrounding silhouette."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from time import perf_counter

import cv2
import numpy as np

from .continuous_pair import read_verdicts,screen
from .field_scale import digest
from .frozen_pairs import create
from .pass_checks import AIRPORTS

SCORES=('intensity','edges')
CUTS=(.25,.4,.55,.7)
SOURCES=('bhx','bbu')
# Coordinates in apparent engine spacings, with two separated discs suppressed.
Y,X=np.mgrid[:80,:144].astype(np.float32)
X=(X-71.5)/64.
Y=(Y-39.5)/64.-.10
CONTEXT=(np.abs(X)-.5)**2+Y**2>.36**2

DDL="""
CREATE TABLE observations(source TEXT,frame INTEGER,t_s REAL,x1 REAL,y1 REAL,
 x2 REAL,y2 REAL,score REAL,side INTEGER,reason TEXT,spacing_px REAL,
 fraction REAL,intensity REAL,edges REAL,elapsed_ms REAL,review TEXT,
 PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE decisions(source TEXT,frame INTEGER,policy TEXT,elapsed_s REAL,
 ratio REAL,movement REAL,reason TEXT,issued INTEGER,baseline INTEGER,
 PRIMARY KEY(source,frame,policy),FOREIGN KEY(source,frame) REFERENCES observations) WITHOUT ROWID;
CREATE VIEW results AS SELECT source,frame,t_s,policy,review,issued,baseline,
 d.reason AS decision,o.reason AS proposal,fraction,score,intensity,edges,elapsed_ms
 FROM decisions d JOIN observations o USING(source,frame);
"""


def rectify(image,coords):
    x,y,u,v=coords
    if image.ndim!=2 or not np.isfinite(coords).all() or u-x<1.:
        raise ValueError('expected ordered centers on a gray image')
    a=(x+u)/2+X*(u-x)-Y*(v-y)
    b=(y+v)/2+Y*(u-x)+X*(v-y)
    h,w=image.shape
    inside=(a>1)&(a<w-2)&(b>1)&(b<h-2)
    out=cv2.remap(image,a.astype(np.float32),b.astype(np.float32),cv2.INTER_LINEAR)
    return out,inside


def similarity(a,b,mask):
    x,y=a[mask].astype(float),b[mask].astype(float)
    if not len(x):
        return None
    x-=x.mean()
    y-=y.mean()
    n=float(np.linalg.norm(x)*np.linalg.norm(y))
    return float(np.clip(x@y/n,-1.,1.)) if n>1.e-6 else None


def edges(image):
    x=cv2.Sobel(image,cv2.CV_32F,1,0)
    y=cv2.Sobel(image,cv2.CV_32F,0,1)
    return cv2.magnitude(x,y)


def compare(reference,current):
    a,left=reference
    b,right=current
    valid=CONTEXT&left&right
    fraction=float(valid.sum()/CONTEXT.sum())
    if fraction<.65:
        return fraction,None,None
    gray=similarity(a,b,valid)
    # Remove a one-pixel border around the excluded discs before aggregating derivatives.
    inner=cv2.erode(valid.astype(np.uint8),np.ones((3,3),np.uint8)).astype(bool)
    def cells(v):
        return v.reshape(10,8,18,8).sum((1,3))
    grad=similarity(cells(edges(a)*inner),cells(edges(b)*inner),cells(inner)>=20)
    return fraction,gray,grad


def extract(path,rows,stop):
    wanted={r[0]:r[2:6] for r in rows if r[-1] is not None}
    cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    features={}
    ref=None
    try:
        for i in range(max(wanted)+1):
            if i%30==0:
                stop()
            if not cap.grab():
                raise ValueError('incomplete decoded timeline')
            if i not in wanted:
                continue
            ok,img=cap.retrieve()
            if not ok:
                raise ValueError('missing image')
            gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
            start=perf_counter()
            patch=rectify(gray,wanted[i])
            if ref is None:
                ref=patch
            value=compare(ref,patch)
            features[i]=(*value,(perf_counter()-start)*1000.)
    finally:
        cap.release()
    if set(features)!=set(wanted) or min(features)!=rows[0][0]:
        raise ValueError('missing seed or incomplete features')
    return features


def policies(rows,features):
    for method in ('restart_only','scale','score80'):
        yield method,list(screen(rows,method))
    for i,score in enumerate(SCORES,1):
        for cutoff in CUTS:
            filtered=[]
            for r in rows:
                if r[-1] is not None and r[0]!=rows[0][0]:
                    value=features[r[0]][i]
                    if value is None or value<cutoff:
                        r=(*r[:-2],'no_context' if value is None else 'appearance',None)
                filtered.append(r)
            yield score+str(round(100*cutoff)),list(screen(filtered,'restart_only'))


def frozen(src,code):
    if code=='bhx':
        sql="""SELECT frame,status,emitted FROM decisions WHERE region='entire'
               AND scene='natural' AND method='ratio125' ORDER BY frame"""
    else:
        sql="""SELECT frame,reason,issued FROM decisions WHERE policy='restart_only' ORDER BY frame"""
    return {i:(s,v) for i,s,v in src.execute(sql)}


def run(a,files,db,stop):
    db.executescript(DDL)
    db.execute('INSERT INTO meta VALUES (?,?)',('settings',json.dumps(dict(
        scores=SCORES,cuts=CUTS,opencv=cv2.__version__,numpy=np.__version__,
        units='presentation seconds, pixels, milliseconds, dimensionless correlations'))))
    for code in SOURCES:
        stop()
        clip,archive,labels,proof=[files[code+'_'+k] for k in ('clip','archive','labels','proof')]
        sidecar=json.loads(proof.read_bytes())
        with closing(sqlite3.connect(archive.resolve().as_uri()+'?mode=ro',uri=True)) as src:
            meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
            source=meta['source'] if code=='bhx' else meta['hashes']['clip']
            if (source!=digest(clip) or source!=AIRPORTS[code][-1] or digest(labels)!=sidecar['review']
                or digest(archive)!=sidecar['study' if code=='bhx' else 'source']):
                raise ValueError('review or source mismatch')
            db.execute('INSERT INTO meta VALUES (?,?)',(code,json.dumps(meta)))
            rows=list(src.execute("""SELECT frame,t_s,x1,y1,x2,y2,score,side,reason,spacing_px
                                     FROM observations WHERE region='entire' ORDER BY frame"""))
            features=extract(clip,rows,stop)
            decisions=dict(policies(rows,features))
            baseline=frozen(src,code)
            if baseline!={r[0]:r[-2:] for r in decisions['restart_only']}:
                raise ValueError('frozen decisions changed')
            # Only now join the visual review, after the full stream for every policy.
            labels_by_frame=read_verdicts(src,labels)
            for r in rows:
                verdict=labels_by_frame.get(('entire',r[0]))
                if r[0]!=rows[0][0] and (r[-1] is not None)!=(verdict is not None):
                    raise ValueError('review gap')
                db.execute('INSERT INTO observations VALUES ('+','.join(['?']*16)+')',
                           (code,*r,*features.get(r[0],(None,)*4),verdict))
            for policy,releases in decisions.items():
                for i,*out in releases[1:]:
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)',
                               (code,i,policy,*out,baseline[i][1]))
        print('Checked',len(rows)-1,'post-seed opportunities',flush=True)


def summarize(db):
    db.row_factory=sqlite3.Row
    for source in SOURCES:
        first=db.execute('SELECT min(t_s) FROM observations WHERE source=?',(source,)).fetchone()[0]
        for policy, in db.execute('SELECT DISTINCT policy FROM decisions WHERE source=? ORDER BY policy',(source,)):
            counts=Counter()
            last=first
            longest=0.
            for r in db.execute('SELECT * FROM results WHERE source=? AND policy=? ORDER BY frame',(source,policy)):
                counts['scheduled']+=1
                issued=r['issued']
                longest=max(longest,r['t_s']-last)
                tag=r['review']
                if issued:
                    counts['issued']+=1
                    counts[tag]+=1
                    if r['decision']=='restarted':
                        counts['restart_'+tag]+=1
                    if tag=='both':
                        last=r['t_s']
                else:
                    counts[r['decision']]+=1
                if r['baseline']!=issued:
                    counts[('new_' if issued else 'lost_')+tag]+=1
            fields=('scheduled issued both wrong uncertain restart_both restart_wrong restart_uncertain '
                    'lost_both lost_wrong lost_uncertain new_both new_wrong new_uncertain '
                    'weak absent ambiguous pending scale_rejected weak_score jump no_context appearance').split()
            if set(counts)-set(fields) or sum(counts[k] for k in fields[14:])+counts['issued']!=counts['scheduled']:
                raise ValueError('unaccounted outcome')
            yield dict(source=source,policy=policy,**{k:counts[k] for k in fields},
                       longest_gap_s=round(longest,4),tail_gap_s=round(r['t_s']-last,4))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for code in SOURCES:
        for k in ('clip','archive','labels','proof'):
            p.add_argument(code+'_'+k,type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.csv.exists():
        p.error('fresh output required')
    cv2.setNumThreads(1)
    files={k:v for k,v in vars(a).items() if k.startswith(('bhx_','bbu_'))}
    files.update({k:Path(__file__).with_name(k+'.py') for k in
                  ('pair_context','continuous_pair','relock_inspect','pass_checks')})
    create(a,'pair_context_v1',files,lambda db,stop:run(a,files,db,stop))
    with closing(sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(summarize(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
