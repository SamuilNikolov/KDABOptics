"""Matched 1 Hz schedules for omitted latency and a restricted independent-clock policy."""
import numpy as np

from .rolling_evidence import CHANGE, N
from .screen_vote import project

EXTRA_MS=(100,250,500,750,1000,1500)
PROFILES=('sustained','pulse','ramp','bursty')
CLOCKS=('primary','shared','bounded','sparse','independent_only','verified')
SEED=480214


def plans():
    yield 'none',0
    for name in PROFILES:
        for ms in EXTRA_MS:
            yield name,ms


def schedules(draws):
    """A fixed random stream for all passages and severities; no use of aircraft state."""
    if type(draws)!=int or draws<1:
        raise ValueError('bad draw count')
    late=np.arange(N)-CHANGE
    run=np.zeros(draws,bool)
    profile=np.zeros((draws,N))
    rng=np.random.default_rng(SEED)
    for j in range(CHANGE,N):
        run=rng.random(draws)<np.where(run,.75,.30)
        profile[:,j]=run
    levels={'none':np.zeros(N),'pulse':late==0,'ramp':np.clip((late+1.)/(N-CHANGE),0.,1.),
            'sustained':late>=0,'bursty':profile}
    return {(name,ms):np.broadcast_to(levels[name],(draws,N))*(ms/1000.) for name,ms in plans()}


def compare(report,station,speed,frame,primary,independent,shared,available,clock):
    """Classify using only supplied clock readings, never the hidden delay or arrival truth."""
    if (clock not in CLOCKS or not available.shape==independent.shape==primary.shape==shared.shape
            or available.dtype.kind!='b' or not np.isfinite(independent).all()
            or not np.isfinite(shared).all()):
        raise ValueError('bad clock signals')
    if clock=='bounded':
        tag=np.full_like(primary,np.nan,dtype=float)
    elif clock=='primary':
        tag=primary
    elif clock=='verified':
        tag=independent
    else:
        tag=np.where(available,shared if clock=='shared' else independent,np.nan)
    interval=project(report,station,speed,frame,primary,tag)
    if clock=='independent_only':
        interval[~available]=np.nan
    return interval
