"""Development stress conditions for colored position errors and sample-time jitter."""
from dataclasses import replace

import numpy as np

from flight import sample
from .reserve_protocol import identifier
from .startup_controls import packets

# Standard deviation per axis, correlation at 200 ms, timestamp variation in seconds.
STRESS = dict(quick6=(6.,.4,0.),middle6=(6.,.65,0.),long3=(3.,.975,0.),
              long6=(6.,.975,0.),timed6=(6.,.9,.04),timed_quick6=(6.,.4,.04))


def transform(noise,t,rho):
    """Recover innovations from a matched 0.9 draw and apply a new covariance."""
    dt = np.diff(t)/.2
    if (not 0<=rho<1 or not np.all(dt>0.) or np.shape(noise)!=(len(t),3)
            or not np.isfinite(noise).all() or not np.isfinite(dt).all()):
        raise ValueError('invalid matched noise series')
    a = (.9**dt)[:,None]
    b = (rho**dt)[:,None]
    result = np.array(noise,float,copy=True)
    result[1:] = (noise[1:]-a*noise[:-1])*np.sqrt((1.-b*b)/(1.-a*a))
    for j,r in enumerate(b[:,0],1):
        result[j] += r*result[j-1]
    return result


def observations(points,noise,t,track,station,condition,tag):
    sigma,rho,clock = STRESS[condition]
    out = transform(noise,t,rho)*(sigma/3.)
    if clock:
        rng = np.random.default_rng(int(identifier(['stress873',tag])[:16],16))
        jitter = np.clip(rng.normal(0.,clock,len(t)),-.12,.12)
        out += sample(track,station+t+jitter)[:,:3]-points
    return out


def circuit(fleet,actor,seed,condition):
    if condition not in STRESS:
        yield from packets(fleet,actor,seed,condition)
        return
    seq = list(packets(fleet,actor,seed,'matched'))
    track = fleet.tracks[actor]
    t = np.array([p.stamp for p in seq])
    points = sample(track,t)[:,:3]
    noise = np.array([p.point for p in seq])-points
    shift = observations(points,noise,t,track,0.,condition,['circuit',actor,seed])
    for p,q in zip(seq,points+shift,strict=True):
        yield replace(p,point=q)
