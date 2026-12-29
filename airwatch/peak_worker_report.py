"""Check matched search times and landmark decisions against the frozen serial replay."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path

from .anchor_comparison import write
from .field_scale import digest
from .peak_workers import ORDERS
from .peak_track import MODES
from .rear_contrast_study import read
from .rear_match import error
from .refresh_summary import quantile

PERIOD_MS={'bhx':1001./15.,'bbu':40.}


def backlog(times,costs):
    """FIFO replay assuming no decode, selection, setup or display cost."""
    end=None
    previous=None
    for t,c in zip(times,costs,strict=True):
        if (not isfinite(t) or not isfinite(c) or c<0.
                or previous is not None and t<=previous):
            raise ValueError('invalid exposure or service time')
        end=max(t,end if end is not None else t)+c
        yield end-t
        previous=t


def check(known,xy):
    if known is None:
        return 'uncertain'
    if xy is None:
        return 'withheld'
    return 'correct' if error(xy,known)[1]<=.10 else 'wrong'


def report(db,clips,source):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if (meta['study']!='peak_workers_v1' or list(map(list,ORDERS))!=meta['settings']['orders']
            or set(MODES)!=set(meta['settings']['modes'])):
        raise ValueError('unrecognized timings')
    for name,period in PERIOD_MS.items():
        inputs={i:(t,n) for i,t,n in clips.execute("""SELECT frame,t_s,n FROM exposures
                        WHERE source=? ORDER BY frame""",(name,))}
        xy={(i,j):tuple(x) for i,j,*x in clips.execute("""SELECT frame,rank,x1,y1,x2,y2
                        FROM candidates WHERE source=?""",(name,))}
        known={i:tuple(x) if label=='both' else None for i,label,*x in source.execute(
            """SELECT frame,review,x1,y1,x2,y2 FROM frames WHERE source=? AND review!='seed'""",(name,))}
        if (len(inputs)!={'bhx':276,'bbu':553}[name] or sum(x is not None for x in known.values())!=19
                or not known.keys()<=inputs.keys()
                or set(xy)!={(i,j+1) for i,(_,n) in inputs.items() for j in range(n)}):
            raise ValueError('missing samples')
        costs={}
        counters={}
        for b,order in enumerate(ORDERS):
            for ordinal,workers in enumerate(order):
                key=(name,b,workers)
                observations=list(db.execute('''SELECT frame,t_s,search_ms,score_delta,ordinal
                     FROM frames WHERE source=? AND block=? AND workers=? ORDER BY frame''',key))
                if [(i,t,o) for i,t,_,_,o in observations]!=[(i,x[0],ordinal) for i,x in inputs.items()]:
                    raise ValueError('order or timestamp differs')
                changed={(i,j):tuple(x) for i,j,*x in db.execute('''SELECT frame,rank,x1,y1,x2,y2
                           FROM changes WHERE source=? AND block=? AND workers=?''',key)}
                shifted={k for k,v in changed.items() if v!=xy[k]}
                lat=list(backlog([t*1000. for i,t,c,s,o in observations],
                                 [c for i,t,c,s,o in observations]))
                costs[b,workers]=[(c,s,l) for (_,_,c,s,_),l in zip(observations,lat,strict=True)]
                by={mode:Counter() for mode in MODES}
                for i,m,j,r,j0,r0 in db.execute('''SELECT frame,mode,rank,reason,prior_rank,prior_reason
                           FROM choices WHERE source=? AND block=? AND workers=?''',key):
                    base=xy[i,j0] if j0 is not None else None
                    value=changed.get((i,j),xy[i,j]) if j is not None else None
                    a=by[m]
                    a['decisions']+=1
                    a['rank_or_reason']+=int((j,r)!=(j0,r0))
                    a['different_pair']+=int(base!=value)
                    if i in known:
                        prev=check(known[i],base)
                        outcome=check(known[i],value)
                        a[outcome]+=1
                        a['uncertain_issued']+=int(outcome=='uncertain' and value is not None)
                        a['changed_review']+=int(prev!=outcome)
                for mode,a in by.items():
                    if a['decisions']!=len(inputs) or sum(a[x] for x in ('correct','wrong','withheld'))!=19:
                        raise ValueError('missing evaluation')
                    a['candidate_changes']=len(shifted)
                    a['changed_frames']=len({i for i,_ in shifted})
                    a['winner_changes']=sum(j==1 for i,j in shifted)
                    counters[b,workers,mode]=a
        for blocks in [[k] for k in range(len(ORDERS))]+[list(range(len(ORDERS)))]:
            for w in (1,2,3):
                tmp=[x for b in blocks for x in costs[b,w]]
                prior=[x[0] for b in blocks for x in costs[b,1]]
                service,delta,fifo=map(list,zip(*tmp,strict=True))
                result=dict(source=name,block=blocks[0] if len(blocks)==1 else 'all',workers=w,
                    period_ms=round(period,6),frames=len(service),search_p50_ms=quantile(service,.50),
                    search_p95_ms=quantile(service,.95),search_p99_ms=quantile(service,.99),
                    max_ms=quantile(service,1.),max_score_delta=max(delta),
                    paired_delta_ms=quantile([x-y for x,y in zip(service,prior,strict=True)],.5),
                    over_period=sum(x>period for x in service),over33=sum(x>1000./30 for x in service),
                    saved=sum(x<=period<y for x,y in zip(service,prior,strict=True)),
                    added=sum(y<=period<x for x,y in zip(service,prior,strict=True)),
                    fifo_late=sum(x>period for x in fifo),fifo_p95_ms=quantile(fifo,.95))
                for m in MODES:
                    a=sum((counters[b,w,m] for b in blocks),Counter())
                    columns=('candidate_changes','changed_frames','winner_changes','rank_or_reason',
                             'different_pair','correct','wrong','withheld','uncertain',
                             'uncertain_issued','changed_review')
                    yield dict(**result,mode=m,**{k:a[k] for k in columns})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('workers','peaks','source','csv'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    with read(a.workers) as db,read(a.peaks) as clips,read(a.source) as source:
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if any(digest(getattr(a,k))!=hashes[k] for k in ('source','peaks')):
            raise ValueError('different input files')
        rows=list(report(db,clips,source))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.workers),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
