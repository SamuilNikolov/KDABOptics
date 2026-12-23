"""Apparent-motion sensitivity to an externally supplied increase in report age."""
import numpy as np

from . import motion_noise,onset_refit

OFFSETS = (-100,-50,-25,0,25,50,100)
DELAYS = (0,200)
BANK = tuple(sorted({h+d for h in DELAYS for d in OFFSETS}))
METHODS = ('linked',*BANK)


def adjust(value,velocity,lag_ms):
    """Positive lag denotes a report that describes an older state than before."""
    x,v = np.asarray(value,float),np.asarray(velocity,float)
    if (x.shape!=v.shape or x.ndim not in (1,2) or x.shape[-1]!=2 or x.size==0
            or not np.isfinite(x).all() or not np.isfinite(v).all()
            or type(lag_ms) not in (int,float) or not -300<=lag_ms<=300):
        raise ValueError('expected right/up pairs and a signed lag increase within 300 ms')
    return x+(lag_ms*.001)*v


def estimate(t,u,p,exposure):
    fits,split,ratio = motion_noise.estimate(t,u,p,exposure)
    motion = onset_refit.estimate(t,u,p)['linked']
    if not np.array_equal(motion['when'],split):
        raise ValueError('changed onset')
    values = {'linked':fits['linked']}
    for h in BANK:
        values[h] = adjust(fits['persistent'],motion['velocity'],h)
    return values,split,ratio
