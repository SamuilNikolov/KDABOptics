"""Visualize one delivered report at a time against an independent camera fit."""
from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class AgeWindow:
    stamp: float
    report: tuple
    velocity: tuple
    gap: float
    lower: float
    upper: float
    min_age: float
    max_age: float

    def overlaps(self,tolerance=20.):
        if not math.isfinite(tolerance) or tolerance<0:
            raise ValueError('invalid comparison band')
        return self.lower<=tolerance and self.upper>=-tolerance

    def project(self,lens,now,*,expiry=1.):
        """Advance the two endpoints for display only. Hide stale or partial spans."""
        if not math.isfinite(now) or not 0.<expiry<=3.:
            raise ValueError('invalid display clock')
        elapsed=now-self.stamp
        if not 0.<=elapsed<expiry:
            return None
        seconds=elapsed+np.array([self.min_age,self.max_age])
        points=np.asarray(self.report)+seconds[:,None]*np.asarray(self.velocity)
        uv,inside=lens.project(points)
        if not np.all(inside) or not np.isfinite(uv).all():
            return None
        return uv


def compare_epoch(stamp,position,velocity,report,axis,*,min_age=0.,max_age=.8):
    """Camera minus report along the supplied axis, in metres.

    Inputs share a local ENU frame. Camera state is at report receipt.
    Time uncertainty covers only the supplied age bounds under constant
    optical velocity. Neither identity nor clock quality is inferred.
    """
    if not math.isfinite(stamp) or not 0.<=min_age<=max_age<=5.:
        raise ValueError('invalid time or age bounds')
    p,v,r,a=(np.asarray(q,float) for q in (position,velocity,report,axis))
    if (any(q.shape!=(3,) or not np.isfinite(q).all() for q in (p,v,r,a))
            or abs(np.linalg.norm(a)-1.)>1.e-6):
        raise ValueError('need finite ENU points, velocity and unit direction')
    gap=float((p-r)@a)
    speed=float(v@a)
    lo,hi=sorted((gap-min_age*speed,gap-max_age*speed))
    return AgeWindow(stamp,tuple(r),tuple(v),gap,lo,hi,min_age,max_age)
