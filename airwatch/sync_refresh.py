"""Refresh one rig's relative clock with earlier exposures, keeping its old yaw calibration."""
from dataclasses import replace

from .turn_sync import Correction, equations, estimate, spin

MODES={'raw':(0,0.),'reuse':(0,0.),'prefix':(0,0.),'roll2':(60,0.),
       'roll4':(120,0.),'gate4':(120,2.)}
STEP=15


def update(eyes,u,v,prior,multiplier=0.):
    """No target positions or timestamps from the transmitted flight track are used."""
    fit=estimate(equations(eyes,u,spin(v,prior.heading_deg)),False)
    if fit.reason!='accepted':
        return replace(fit,age_s=prior.age_s,heading_deg=prior.heading_deg)
    if multiplier>0. and abs(fit.age_s-prior.age_s)<=multiplier*fit.age_se_s:
        return replace(fit,reason='retain',age_s=prior.age_s,heading_deg=prior.heading_deg)
    return replace(fit,heading_deg=prior.heading_deg)


def plan(eyes,u,v,prior,start,stop,train,mode):
    """One correction per half second. Never use a frame at or after the block start."""
    span,multiplier=MODES[mode]
    if not (len(u)==len(v) and max(train,span)<=start<stop<=len(u) and train>12):
        raise ValueError('invalid update interval')
    if mode=='raw':
        fixed=Correction(0,'raw',0.,0.)
    elif mode=='prefix':
        fixed=update(eyes,u[:train],v[:train],prior)
    else:
        fixed=prior
    for k in range(start,stop,STEP):
        yield k,(update(eyes,u[k-span:k],v[k-span:k],prior,multiplier) if span else fixed)
