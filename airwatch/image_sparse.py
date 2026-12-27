"""Causal comparison of intermittent position timestamps in local camera replays."""
import numpy as np

from . import image_epoch as epoch
from . import image_geometry as geometry
from . import image_epoch_results as report

SCENARIOS = ('complete','loss','half','quarter','burst','jump','rough','absent')
POLICIES = ('adjacent','bridge','carry','api')
METHODS = dict(strict='nominal',logistic='protected')


def channel(ds,scenario,*,salt=0):
    """Construct a synthetic measurement channel outside the estimator."""
    _,counts,_,r = ds
    if scenario not in SCENARIOS:
        raise ValueError('unknown source')
    tag,_ = epoch.measurement(r,dict(loss='loss',rough='ms100',jump='jump').get(scenario,'ms50'))
    idx = np.repeat(np.arange(len(counts)),counts)
    u = np.random.default_rng(297619+salt).random(len(r))
    if scenario=='absent':
        tag[:] = np.nan
    elif scenario=='burst':
        start = np.random.default_rng(88422+salt).uniform(2.,10.,len(counts))[idx]
        tag[(r[:,0]>=start)&(r[:,0]<start+4.)] = np.nan
    elif scenario in ('half','quarter','jump','rough'):
        tag[u>=(.25 if scenario=='quarter' else .5)] = np.nan
    return tag


def select(counts,release,api,tag,policy):
    """Only use information delivered by the current release, never backfill."""
    index = np.repeat(np.arange(len(counts)),counts)
    if (policy not in POLICIES or release.shape!=index.shape or tag.shape!=index.shape
            or api.shape!=index.shape or not np.isfinite(release).all() or not np.isfinite(api).all()
            or np.any((np.diff(release)<0.)&(np.diff(index)==0))):
        raise ValueError('invalid policy or report ordering')
    valid = np.isfinite(tag)&(tag<=release)
    sample = np.where(valid,tag,np.nan)
    keep = np.ones(len(tag),bool)
    if policy=='bridge':
        keep = valid
    elif policy=='api':
        sample = np.where(valid,tag,api)
    elif policy=='carry':
        # Hold the most recent observed age for up to three seconds.
        prior = np.maximum.accumulate(np.where(valid,np.arange(len(index)),-1))
        j = np.maximum(prior,0)
        use = (~valid)&(prior>=0)&(index==index[j])&(release-release[j]<=3.)
        sample[use] = api[use]-(api[j[use]]-tag[j[use]])
    return keep,sample[keep],index[keep]


def comparisons(ds,tag,policy):
    lengths,counts,frames,r = ds
    keep,sample,idx = select(counts,r[:,0],r[:,1],tag,policy)
    if not len(idx):
        # The first-decision routine indexes a dummy row on abstention.
        # Keeping invalid positions here cannot produce a usable comparison.
        keep,sample,idx = select(counts,r[:,0],r[:,1],tag,'adjacent')
    data = r[keep]
    pos,available = epoch.nearest(frames,lengths,idx//len(epoch.study.CASES),sample,data[:,0])
    objects = frames[pos,2:].reshape(len(pos),epoch.study.SLOTS,5)
    for sign in epoch.SIGNS:
        row = data[:,:8].copy()
        row[:,2:5] += sign*data[:,16:19]
        a,b = epoch.compare(row,sample,frames[pos,0],objects[:,:,:4],available,idx,
                            geometry.SIGMA,floor=geometry.FLOOR)
        labels = objects[np.arange(len(idx)),a['slot'],4]>0.
        yield idx,data[:,0],a,b,labels,sign*data[:,15]


def decisions(ds,tag,policy,spec):
    arms = {method:[] for method in METHODS}
    for idx,release,a,b,labels,y in comparisons(ds,tag,policy):
        choices = geometry.screens(a,b,spec['weights'])
        for method,key in METHODS.items():
            cut = spec['cuts'][method][key]
            decision = report.first(len(ds[1]),idx,choices[method],labels,y,method,cut,release)
            arms[method].append(decision)
    return arms


def predict(ds,tag,policy,spec):
    return {key:report.outcomes(v) for key,v in decisions(ds,tag,policy,spec).items()}
