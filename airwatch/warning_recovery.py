"""Score time to usable reacquisition after a large optical miss, including censoring."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .sync_warning import RULES
from .turn_study import unpack
from .warning_study import CASES, TEST, switch


def recovery(distance):
    """Ticks from the first >=20 m miss to a pair of consecutive <5 m positions.

    Missing samples interrupt the streak. -1 denotes no harm or no recovery.
    """
    x=np.asarray(distance,float)
    if x.ndim!=1 or not len(x) or np.isinf(x).any() or (x<0.).any():
        raise ValueError('invalid error trace')
    bad=np.flatnonzero(x>=20.)
    if not len(bad):
        return -1,-1,False
    good=x<5.
    hits=np.flatnonzero(good[1:]&good[:-1])+1
    hits=hits[hits>bad[0]]
    return int(bad[0]),int(hits[0]-bad[0]) if len(hits) else -1,bool(len(hits) and bad[-1]>hits[0])


def collect(db):
    for name,(_,step,_) in CASES.items():
        start=step or 0
        for method in ('reuse','roll2',*RULES):
            control=method in ('reuse','roll2')
            events=list(db.execute('''SELECT id,draw,old_metrics,fresh_metrics,alarm FROM signals
                       JOIN diagnostics USING(id,draw,scenario) WHERE scenario=? AND method=?
                       ORDER BY id,draw''',(name,'long4' if control else method)))
            if [r[:2] for r in events]!=[(i,j) for i in range(1,11) for j in range(6)]:
                raise ValueError('unpaired draws')
            for pause in ((0,) if control else (0,10,20)):
                outcomes=[]
                for _,_,a,b,z in events:
                    old,fresh=(unpack(buf,(len(TEST),7))[:,0] for buf in (a,b))
                    alarm=unpack(z,(len(TEST),),'u1').astype(bool)
                    mode=(np.full(len(TEST),int(method=='roll2')) if control else switch(alarm,pause))
                    dist=np.where(mode==2,np.nan,np.where(mode==1,fresh,old))
                    outcomes.append(recovery(dist[start:]))
                harm,delay,recur=np.asarray(outcomes).T
                ok=delay>=0
                yield dict(scenario=name,method=method,pause_s=pause/10.,sequences=len(events),
                           with_large=int((harm>=0).sum()),regained=int(ok.sum()),
                           censored=int(((harm>=0)&~ok).sum()),relapsed=int(recur.sum()),
                           conditional_median_s=float(np.median(delay[ok])/10.) if ok.any() else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    with read(a.source) as db:
        meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
        if (meta['study']!='warning_study_v1' or
            meta['hashes']['warning_study']!=digest(Path(__file__).with_name('warning_study.py'))):
            raise ValueError('different warning study')
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
