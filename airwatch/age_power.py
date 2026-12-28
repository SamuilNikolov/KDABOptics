"""Sensitivity to a uniform late position shift with frozen optical links."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path

import numpy as np

from .age_provenance import compare
from .age_provenance_trials import windows

CASES=('fresh','jitter','mixed','missing','silent_restart','false_valid')
MODES=('independent','shared','required')
SHIFTS=(10,20,25,30,35,40,50,60,80,100,120)


def rows(bases):
    pool=defaultdict(list)
    for base in bases:
        for info,_,tags,_,d,v,t,usable,wrong,_ in windows(base):
            if info['case'] not in CASES:
                continue
            for mode in MODES:
                evidence=compare(d,v,t,usable,tags,mode=mode)
                active=usable&(tags.group>0) if mode=='required' else usable
                suspect=(wrong&active).any(-1)
                key=info['cohort'],info['case'],mode
                pool[key].append((evidence.lower,evidence.upper,evidence.eligible,suspect))
    for (cohort,case,mode),items in sorted(pool.items()):
        lo,hi,eligible,suspect=[np.concatenate(x) for x in zip(*items,strict=True)]
        clean=eligible&~suspect
        finite=eligible&np.isfinite(lo)&np.isfinite(hi)
        for meters in SHIFTS:
            positive=clean&(lo+meters>=20.)
            negative=clean&(hi-meters<=-20.)
            # The unknown shift has no effect on association or optical support.
            both=positive&negative
            within=(lo>=-10.)&(hi<=10.)
            yield dict(cohort=cohort,case=case,method=mode,meters=meters,
                       trials=len(lo),eligible=int(eligible.sum()),finite=int(finite.sum()),
                       positive=int(positive.sum()),negative=int(negative.sum()),
                       both=int(both.sum()),both_precise=int((both&within).sum()))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',nargs='+',type=Path)
    args=p.parse_args()
    if len(set(b.name for b in args.trials))!=len(args.trials):
        p.error('duplicate trials')
    results=list(rows(args.trials))
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
