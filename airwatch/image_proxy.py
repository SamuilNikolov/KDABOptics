"""Position timestamps that instead describe a later stage of the 1 Hz pipeline."""
import numpy as np

from . import image_defense as defense
from . import image_defense_results as comparison

SALT = 892000
FRACTIONS = dict(age05=.05,age10=.10,age20=.20,age30=.30,age50=.50,pulse=1.)
MIX = dict(mix01=.01,mix05=.05,mix20=.20,api05=.05)
CHANNELS = ('clean',*FRACTIONS,*MIX,'burst','switch')
POLICIES = ('trust','min100','min200','flagged','incomplete')
SCREENS = {'original':('fixed','original','default'),
           'padded':('fixed','padded600','default'),
           'learned':('external','learned','strict'),
           'wide':('external','learned','wide')}


def simulate(ds,name,*,salt=SALT):
    """Create the fixture. The estimator only sees delivered tags and an optional quality flag."""
    if name not in CHANNELS:
        raise ValueError('unknown timestamp substitution')
    _,counts,_,r = ds
    tags = defense.band.sparse.channel(ds,'half',salt=salt)
    idx = np.repeat(np.arange(len(counts)),counts)
    rng = np.random.default_rng(salt+1)
    u = rng.random(len(r))
    begin = rng.uniform(2.,10.,len(counts))[idx]
    if name=='clean':
        factor = np.zeros(len(r))
    elif name in FRACTIONS:
        factor = np.full(len(r),FRACTIONS[name])
    elif name in MIX:
        factor = (u<MIX[name]).astype(float)
    else:
        factor = ((r[:,0]>=begin)&((r[:,0]<begin+3.)|(name=='switch'))).astype(float)
    # Preserve the original tag jitter and quantize the resulting epoch, including proxies.
    endpoint = r[:,1] if name=='api05' else r[:,8]
    altered = r.copy()
    altered[:,9] += factor*(endpoint-r[:,9])
    noisy = defense.band.sparse.channel((ds[0],counts,ds[2],altered),'half',salt=salt)
    if not np.array_equal(np.isfinite(noisy),np.isfinite(tags)):
        raise ValueError('tag mask changed')
    flag = factor>0.
    caught = rng.random(len(r))<np.where(flag,.90,.01)
    return noisy,flag,caught


def filter_tags(tags,api,policy,*,suspect=None):
    """Optional flag indicates an uncertain timestamp source. No correction with truth."""
    if policy not in POLICIES or tags.shape!=api.shape or not np.isfinite(api).all():
        raise ValueError('invalid filter inputs')
    keep = np.isfinite(tags)
    if policy in ('flagged','incomplete'):
        if suspect is None or suspect.dtype!=np.bool_ or suspect.shape!=tags.shape:
            raise ValueError('missing timestamp source flags')
        keep &= ~suspect
    elif policy in ('min100','min200'):
        keep &= api-tags>=(.1 if policy=='min100' else .2)
    return np.where(keep,tags,np.nan)


def outcomes(ds,tags,models,spec):
    calls = defense.band.first(ds,tags,models,additional=defense.guard.evidence)
    choices = dict(comparison.evaluate_calls(calls,spec))
    return {key:choices[k] for key,k in SCREENS.items()}
