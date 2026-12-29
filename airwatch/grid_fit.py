"""Form an inclusive causal two-second history on the original 30 Hz exposure grid."""
from numbers import Integral

import numpy as np

from .stereo_stream import causal


def window(slots,points,now):
    """Subtract integer indices before converting to elapsed seconds."""
    slots=np.asarray(slots)
    points=np.asarray(points,float)
    if (slots.ndim!=1 or slots.dtype.kind not in 'iu' or not isinstance(now,Integral)
            or not 0<=now<2**60 or points.shape!=(len(slots),3)
            or (slots<0).any() or (slots>=2**60).any()
            or (slots[1:]<=slots[:-1]).any()):
        raise ValueError('expected ordered exposure slots and ENU points')
    start=slots.searchsorted(max(0,int(now)-60))
    end=slots.searchsorted(int(now),side='right')
    offsets=slots[start:end].astype(np.int64)-int(now)
    x=points[start:end]
    if not np.isfinite(x).all():
        raise ValueError('invalid observed position')
    return offsets/30.,x


def fit_slots(slots,points,now):
    dt,x=window(slots,points,now)
    return causal(dt,x,0.)
