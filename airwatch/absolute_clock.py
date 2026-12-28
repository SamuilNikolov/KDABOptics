"""Bound exposure minus position time using a separate frame clock and report age."""
import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from .absolute_gap import COLUMNS as GAP_COLUMNS,estimate,summary


@dataclass(frozen=True)
class Timing:
    low: np.ndarray
    high: np.ndarray
    available: np.ndarray
    measured: np.ndarray
    conflict: np.ndarray


def bounds(frame,frame_error,age,age_error,received,*,max_age_s=None,offset_s=0.,
           reject_zero=True,trust_ceiling=False):
    """One receiver clock per ordered history. A NaN age denotes an absent position tag.

    A single incompatible report withholds the whole history by default.
    The experimental trust_ceiling policy instead assumes a reliable ceiling.
    Missing tags without a separate ceiling are unavailable, never fresh.
    """
    f,j,h,u,r=np.broadcast_arrays(np.asarray(frame,float),np.asarray(frame_error,float),
        np.asarray(age,float),np.asarray(age_error,float),np.asarray(received,bool))
    if (f.ndim==0 or not 1<=f.shape[-1]<=32 or not np.isfinite(offset_s) or offset_s<0.
            or (max_age_s is not None and (not np.isfinite(max_age_s) or max_age_s<0.))
            or np.any(r&(~np.isfinite(f)|~np.isfinite(j)|(j<0.)|np.isinf(h)))
            or np.any(r&np.isfinite(h)&(~np.isfinite(u)|(u<0.)))):
        raise ValueError('invalid frame, position time or error bounds')
    have=r&np.isfinite(h)
    a=h-u-offset_s
    b=h+u+offset_s
    cap=np.inf if max_age_s is None else max_age_s
    conflict=(have&((b<0.)|(a>cap))).any(-1)
    use=have&~conflict[...,None]
    if reject_zero:
        use=use&(a>0.)
    ok=r&(use|(max_age_s is not None))
    if not trust_ceiling:
        ok=ok&~conflict[...,None]
    low=f-j+np.where(use,np.maximum(a,0.),0.)
    high=f+j+np.where(use,np.minimum(b,cap),cap)
    return Timing(np.where(ok,low,np.nan),np.where(ok,high,np.nan),ok,use,conflict)


COLUMNS=GAP_COLUMNS[:4]+['frame_minus_snapshot_s','frame_error_s','age_source','age_s','age_error_s']


def evaluate(rows,*,max_age_s=None,offset_s=0.,reject_zero=True,padding_m=0.):
    labels=[r['sample'].strip() for r in rows]
    if not 1<=len(rows)<=32 or not all(labels) or len(set(labels))!=len(rows):
        raise ValueError('need distinct nonempty sample keys')
    t,d,v,f,j=np.asarray([[r[k] for k in COLUMNS[1:6]] for r in rows],float).T
    if not np.isfinite([t,d,v,f,j]).all():
        raise ValueError('invalid numerical input')
    tags=[]
    for row in rows:
        source=row['age_source']
        if source=='position_epoch':
            h,u=float(row['age_s']),float(row['age_error_s'])
            if not np.isfinite([h,u]).all():
                raise ValueError('invalid age measurement')
            tags.append((h,u))
        elif source in ('missing','receipt','unknown'):
            tags.append((np.nan,np.nan))
        else:
            raise ValueError('invalid age source')
    age,uncertainty=np.asarray(tags).T
    b=bounds(f,j,age,uncertainty,True,max_age_s=max_age_s,offset_s=offset_s,reject_zero=reject_zero)
    pair=estimate(d,v,t,b.available,b.low,b.high,padding_m=padding_m)
    return dict(conflict=bool(b.conflict),measured=int(b.measured.sum()),
                fallback=int((b.available&~b.measured).sum()),unavailable=int((~b.available).sum()),
                **summary(pair))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--max-age-s',type=float)
    p.add_argument('--offset-s',type=float,default=0.)
    p.add_argument('--allow-zero',action='store_true',help='only for a verified zero-age encoding')
    p.add_argument('--padding-m',type=float,default=0.)
    a=p.parse_args()
    with a.input.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f,strict=True)
        if reader.fieldnames!=COLUMNS:
            p.error('expected '+','.join(COLUMNS))
        rows=list(reader)
    if any(None in row or None in row.values() for row in rows):
        p.error('incomplete row or additional field')
    result=evaluate(rows,max_age_s=a.max_age_s,offset_s=a.offset_s,
                    reject_zero=not a.allow_zero,padding_m=a.padding_m)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':
    main()
