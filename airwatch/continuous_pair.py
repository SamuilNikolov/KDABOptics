"""Screen each proposed engine pair in time order on an already reviewed clip."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
from math import dist,isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from .field_scale import digest
from .relock_inspect import catalog

# Minimum normalized correlation, continuous scale limit, movement as a fraction
# of the last issued separation. The original post-gap limit stays fixed at 1.25.
MODES={'restart_only':(0.,None,None),'score80':(.80,None,None),'score85':(.85,None,None),
       'scale':(0.,1.25,None),'motion':(0.,1.25,.50),'motion80':(.80,1.25,.50)}
DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE decisions(region TEXT,scene TEXT,policy TEXT,frame INTEGER,elapsed_s REAL,ratio REAL,
 movement REAL,reason TEXT,issued INTEGER,review TEXT,baseline INTEGER,
 PRIMARY KEY(region,scene,policy,frame)) WITHOUT ROWID;
"""


def screen(rows,policy):
    threshold,limit,max_motion=MODES[policy]
    last=prior=prev_t=None
    streak=0
    for i,t,x,y,u,v,score,side,reason,d in rows:
        if (not isfinite(t) or prev_t is not None and t<=prev_t or
                (d is None)!=(reason!='observed') or
                d is not None and (not all(map(isfinite,(x,y,u,v,d))) or d<=0
                 or last is not None and (score is None or not isfinite(score)))):
            raise ValueError('invalid candidate')
        prev_t=t
        elapsed=None if last is None else t-last[0]
        ratio=motion=None
        if d is not None:
            pair=(t,(x,y),(u,v),d)
            if last is None:
                reason='accepted'
            else:
                ratio=max(d/last[3],last[3]/d)
                motion=max(dist(pair[j],last[j]) for j in (1,2))/last[3]
                if score<threshold:
                    reason='weak_score'
                elif elapsed>1.:
                    linked=(prior is not None and 0.<t-prior[0]<=.16 and abs(d/prior[3]-1.)<=.10
                          and max(dist(pair[j],prior[j]) for j in (1,2))<=.25*prior[3])
                    streak=streak+1 if linked else 1
                    reason='pending' if streak<3 else ('restarted' if ratio<=1.25 else 'scale_rejected')
                elif limit is not None and ratio>limit:
                    reason='jump'
                elif max_motion is not None and motion>max_motion:
                    reason='moved'
                else:
                    reason='accepted'
        accepted=reason in ('accepted','restarted')
        if accepted:
            last=pair
        if reason not in ('pending','scale_rejected'):
            streak=0
        prior=pair if accepted or streak else None
        yield i,elapsed,ratio,motion,reason,int(accepted)


def read_verdicts(source,labels):
    with labels.open(newline='') as f:
        reviews={}
        for row in csv.DictReader(f,strict=True):
            i=int(row['item'])
            if i in reviews or row['verdict'] not in ('both','wrong','uncertain'):
                raise ValueError('invalid verdict')
            reviews[i]=row['verdict']
    items=catalog(source)
    if set(reviews)!={i for i,_,_ in items}:
        raise ValueError('missing review')
    return {(k,p[0]):reviews[i] for i,p,regions in items for k in regions}


def replay(db,src,labels):
    for region in ('central','entire'):
        raw=[r[1:] for r in src.execute('SELECT * FROM observations WHERE region=? ORDER BY frame',(region,))]
        for scene in ('natural','masked'):
            base={i:(state,emit) for i,state,emit in src.execute("""SELECT frame,status,emitted FROM decisions
                      WHERE region=? AND scene=? AND method='ratio125'""",(region,scene))}
            rows=[(*r[:-2],'masked',None) if scene=='masked' and 6<=r[1]<7.5 else r for r in raw]
            for mode in MODES:
                # Run the entire decision stream before looking up review labels.
                path=list(screen(rows,mode))
                c=Counter()
                for k,step in enumerate(path):
                    i,elapsed,ratio,motion,state,emit=step
                    if mode=='restart_only' and base[i]!=(state,emit):
                        raise ValueError('frozen guard mismatch')
                    if k==0:
                        continue
                    tag=labels.get((region,i))
                    before=base[i][1]
                    if (emit or before) and tag is None:
                        raise ValueError('unreviewed output')
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                               (region,scene,mode,*step,tag,before))
                    c['scheduled']+=1
                    c['issued']+=emit
                    if emit:
                        c[tag]+=1
                        c['restarts']+=state=='restarted'
                    if before!=emit:
                        c[('new_' if emit else 'lost_')+tag]+=1
                    if not emit:
                        c[state]+=1
                names=('scheduled','issued','both','wrong','uncertain','restarts','new_both','new_wrong',
                       'new_uncertain','lost_both','lost_wrong','lost_uncertain','absent','ambiguous',
                       'weak','masked','weak_score','jump','moved','pending','scale_rejected')
                yield dict(region=region,scene=scene,policy=mode,**{k:c[k] for k in names})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','labels','review','output','summary'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.output.suffix!='.sqlite' or a.summary.suffix!='.csv' or a.output.exists() or a.summary.exists():
        p.error('new local database and summary required')
    def stop():
        if any((d/'STOP').exists() for d in [a.output.parent,*a.stop_dir]):
            raise InterruptedError('stop requested')
    stop()
    proof=json.loads(a.review.read_text())
    if (digest(a.source)!=proof['study'] or digest(a.labels)!=proof['review']
            or digest(Path(__file__).with_name('relock_inspect.py'))!=proof['code']):
        raise ValueError('different review')
    info=dict(study='continuous_pair_v1',settings=MODES,source=proof['study'],labels=proof['review'],
              code=digest(Path(__file__)),created=datetime.now(timezone.utc).isoformat())
    src=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if json.loads(src.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='relock_transfer_v1':
            raise ValueError('different source')
        marks=read_verdicts(src,a.labels)
        with TemporaryDirectory(dir=a.output.parent) as tmp:
            path=Path(tmp)/'replay.sqlite'
            db=sqlite3.connect(path)
            try:
                db.executescript('PRAGMA user_version=1;'+DDL)
                db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
                rows=list(replay(db,src,marks))
                db.commit()
                if db.execute('PRAGMA quick_check').fetchone()!=('ok',) or len(rows)!=24:
                    raise ValueError('bad study')
            finally:
                db.close()
            stop()
            if a.output.exists():
                raise FileExistsError(a.output)
            path.rename(a.output)
    finally:
        src.close()
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
