"""Along-runway residuals from independently bounded exposure and position times."""
import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from .timing_hints import Evidence,median


@dataclass(frozen=True)
class Windows:
    early: Evidence
    late: Evidence

    def sustained(self):
        """A direction is supported only when both windows agree beyond threshold."""
        return Evidence(np.minimum(self.early.lower,self.late.lower),
                        np.maximum(self.early.upper,self.late.upper),
                        self.early.eligible&self.late.eligible)


def estimate(delta,speed,t,usable,elapsed_min,elapsed_max,*,padding_m=0.):
    """Estimate absolute differences in two windows without fitting the aircraft's clock.

    Delta is reported station minus image station, in m. Elapsed bounds are
    image exposure time minus reported position epoch, in seconds. Negative
    values are allowed. Speed is the camera estimate along the positive axis.
    Both windows require three distinct samples at 8 m/s or faster. Padding
    is a chosen stress allowance and does not imply statistical coverage.
    """
    d,v,ts,ok,low,high=np.broadcast_arrays(
        np.asarray(delta,float),np.asarray(speed,float),np.asarray(t,float),
        np.asarray(usable,bool),np.asarray(elapsed_min,float),np.asarray(elapsed_max,float))
    if (ts.ndim==0 or not 1<=ts.shape[-1]<=32 or not np.isfinite(ts).all()
            or (np.diff(ts,axis=-1)<=0.).any() or not np.isfinite(padding_m)
            or padding_m<0. or np.any(ok&(~np.isfinite(low)|~np.isfinite(high)|(low>high)))):
        raise ValueError('invalid clock bounds, timestamps or padding')
    active=ok&np.isfinite(d)&np.isfinite(v)&(v>=8.)
    early=active&(ts>=1.3)&(ts<6.7)
    late=active&(ts>=9.3)&(ts<14.7)
    eligible=(early.sum(-1)>=3)&(late.sum(-1)>=3)

    def window(mask):
        use=mask&eligible[...,None]
        left=median(d+v*low,use)
        right=median(d+v*high,use)
        return Evidence(left-padding_m,right+padding_m,eligible)
    return Windows(window(early),window(late))


COLUMNS=['sample','snapshot_s','report_minus_camera_m','forward_mps','elapsed_min_s','elapsed_max_s']


def evaluate(rows,padding_m=0.):
    """Single pre-associated track, ordered by local snapshot time, omissions allowed."""
    labels=[r['sample'].strip() for r in rows]
    if not 1<=len(rows)<=32 or not all(labels) or len(set(labels))!=len(rows):
        raise ValueError('need distinct nonempty sample keys')
    values=np.asarray([[r[k] for k in COLUMNS[1:]] for r in rows],float)
    if not np.isfinite(values).all():
        raise ValueError('invalid values')
    t,d,v,lo,hi=values.T
    pair=estimate(d,v,t,True,lo,hi,padding_m=padding_m)
    return summary(pair)


def summary(pair):
    def result(e):
        decision=next(k for k,b in e.classify().items() if b)
        return dict(decision=decision,
                    lower_m=float(e.lower) if e.eligible else None,
                    upper_m=float(e.upper) if e.eligible else None)
    return dict(early=result(pair.early),late=result(pair.late),sustained=result(pair.sustained()))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--padding-m',type=float,default=0.)
    args=p.parse_args()
    with args.input.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        if reader.fieldnames!=COLUMNS:
            p.error('expected '+','.join(COLUMNS))
        rows=list(reader)
    if any(None in r or None in r.values() for r in rows):
        p.error('incomplete row or additional field')
    print(json.dumps(evaluate(rows,args.padding_m),allow_nan=False))


if __name__=='__main__':
    main()
