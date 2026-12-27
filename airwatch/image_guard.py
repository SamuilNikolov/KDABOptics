"""Sensitivity of the first camera-supported discrepancy to a bounded clock step."""
import json

import numpy as np

from . import image_band as band
from . import image_band_results as panel

SALT = 890000
CHANNELS = (*panel.CHANNELS,'extreme','noisy_reset','offset','ramp')
POLICIES = ('original','interval','motion300','motion600','camera600','point600',
            'both600','padded300','padded600','padded900')
DEFAULT = 'padded600'


def sample(ds,name,*,salt=SALT):
    """Only the simulator alters the clocks. Retain the same random tag omissions."""
    if name not in CHANNELS:
        raise ValueError('unknown clock scenario')
    if name in panel.CHANNELS:
        return panel.sample(ds,name,salt=salt)
    lengths,counts,camera,r = ds
    copy = r.copy()
    if name=='extreme':
        copy[:,13] *= 3.
    elif name=='noisy_reset':
        copy[:,13] *= 2.
        copy[:,10] *= 2.
    elif name=='offset':
        copy[:,13] = 4.*r[:,12]
    elif name=='ramp':
        idx = np.repeat(np.arange(len(counts)),counts)
        start = np.full(len(counts),np.inf)
        np.minimum.at(start,idx,np.where(r[:,13]!=0.,r[:,8],np.inf))
        copy[:,13] *= 2.*np.clip((r[:,8]-start[idx])/4.,0.,1.)
    return panel.sample((lengths,counts,camera,copy),'jump',salt=salt)


def evidence(a,b,point):
    """A change in the difference of timestamps moves the velocity integral by |mean v| times dt."""
    velocity = a['speed'][:,None]*a['unit']
    mean = .5*(velocity+np.vstack((velocity[:1],velocity[:-1])))
    return np.column_stack((b['motion'][2],a['ray'],point,band.sparse.epoch.norm(mean),
                            a['speed'],a['step_scale']))


def margins(observed,radius):
    """Signed clearance over the 10 m decision boundary in metres."""
    step,ray,point,speed,current,sigma = observed.T
    motion = abs(step)-10.
    camera = abs(ray)-10.-.6*current
    return dict(original=abs(point)-10.,interval=abs(point)-10.-radius,
                motion300=motion-.3*speed,motion600=motion-.6*speed,
                camera600=camera,point600=abs(point)-10.-.6*current,
                both600=np.minimum(camera,motion-.6*speed),
                padded300=motion-.3*speed-1.5*sigma,
                padded600=motion-.6*speed-1.5*sigma,
                padded900=motion-.9*speed-1.5*sigma)


def clearance(arm,spec):
    radius = next(r for k,p,r in band.bands(arm['x'],spec) if (k,p)==('learned','stress'))
    return margins(arm['evidence'],radius)


def assess(ds,tags,models,spec):
    calls = band.first(ds,tags,models,additional=evidence)
    checks = [clearance(arm,spec) for arm in calls]
    values = {}
    for policy in POLICIES:
        selected = []
        for arm,scores in zip(calls,checks,strict=True):
            keep = arm['issued']&(scores[policy]>0.)
            if policy=='original' and not np.array_equal(arm['issued'],keep):
                raise ValueError('unexpected subthreshold call')
            selected.append(dict(arm,issued=keep,verified=arm['verified']&keep))
        values[policy] = band.sparse.report.outcomes(selected)
    return values


def load_models():
    return band.load_models(),band.validate(json.loads(band.MODEL.read_text()))
