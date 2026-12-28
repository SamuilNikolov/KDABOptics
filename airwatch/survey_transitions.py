"""Matched transitions for each repeated history before and after camera verification."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path

import numpy as np

from .moving_audit import table
from .survey_trials import study,CHALLENGES

OUTCOMES=('ahead','behind','inside','unresolved','unavailable')


def classify(evidence,shift):
    interval,wrong=evidence
    decisions=interval.classify(shift)
    answer=np.full(len(wrong),4,int)
    for i,label in enumerate(OUTCOMES[:4]):
        answer[interval.eligible&~wrong&decisions[label]]=i
    return answer


def transitions(before,after,shift):
    left,right=classify(before,shift),classify(after,shift)
    if left.shape!=right.shape:
        raise ValueError('incompatible histories')
    grid=np.bincount(left*5+right,minlength=25).reshape(5,5)
    return {name:Counter({target:int(n) for target,n in zip(OUTCOMES,row)})
            for name,row in zip(OUTCOMES,grid)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('takes',type=Path,nargs='+')
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.output.exists() or len({b.resolve() for b in a.takes})!=len(a.takes)
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('need a new destination, distinct takes and a UTC offset for any deadline')
    def stopped():
        return (any((d/'STOP').exists() for d in [a.output.parent,*a.stop_dir])
                or (a.until is not None and datetime.now(timezone.utc)>=a.until))
    totals=defaultdict(Counter)
    for i,path in enumerate(a.takes):
        rows=defaultdict(dict)
        for (mode,case,rule),_,entry,_ in study(path,stopped,neighborhood=False):
            rows[mode,case][rule]=entry
        if len(rows)!=len(CHALLENGES):
            raise ValueError('incomplete comparison')
        for (mode,case),entries in rows.items():
            for shift in (-40,0,40):
                result=transitions(entries['reported'],entries['verified'],shift)
                for name,values in result.items():
                    totals[mode,case,shift,name].update(values)
        print(i+1,'/',len(a.takes),flush=True)
    table(a.output,['capture','case','shift_m','before'],totals)


if __name__=='__main__':
    main()
