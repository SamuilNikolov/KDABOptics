"""Angle-only corroboration for a compact, static multicamera mount.

Only bearings and the sensor baseline are used. No range estimate, map, ID
or cooperative state enters the test. A moving target within 75 m can miss
the gate, and valid partners do not imply a useful stereo range.
"""
import numpy as np

def _one_way(a,b,offset,near):
    # A point at range d along a from camera A gives ray a + (A-B)/d
    # from camera B, up to scale. Maximize its cosine to b along the arc
    # from infinite depth to near by solving for the inverse range.
    uv=a@b.T
    uu=(a@offset)[:,None]
    vv=(b@offset)[None,:]
    dd=float(offset@offset)
    slope=uv*dd-uu*vv
    diff=vv-uv*uu
    ratio=np.divide(diff,slope,out=np.zeros_like(slope),where=slope>1e-20)
    k=np.clip(ratio,0,1/near)
    def residual(t):
        r=a[:,None,:]+t*offset
        r/=np.linalg.norm(r,axis=2,keepdims=True)
        return np.linalg.norm(r-b[None,:,:],axis=2)
    # Include both endpoints explicitly when the baseline and a are parallel
    # or the stationary point is a minimum of the cosine.
    return np.minimum(residual(k[:,:,None]),np.minimum(residual(0.),residual(1/near)))

def chord(a,b,offset):
    """Worst of two directed minima in chord units. a and b are unit rays."""
    if np.linalg.norm(offset)>.500001:raise ValueError('compact rig only')
    return np.maximum(_one_way(a,b,offset,75.),_one_way(b,a,-offset,75.).T)
