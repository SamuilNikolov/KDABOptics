"""Compare directional lower limits when only a displacement sign is required."""
import json

import numpy as np

from . import blind_band as band
from . import untimed_change_trials as changing
from .history_floor import credit,lower,maxima

MODEL = band.MODEL.with_name('blind_direction.json')
METHODS = ('fit_pair','linear','median','tail','ray_guard','learn_guard','network_guard')
MODES = ('original','extended','changing','combined')


def sources():
    old = band.base.validate(json.loads(band.base.MODEL.read_text()))
    spec = band.validate(json.loads(band.MODEL.read_text()))
    return old['weights'],spec['weights']


def proposals(q,weights):
    """All candidates require the original pair and ray eligibility."""
    old,spec = weights
    g = q['pair']
    sign = np.sign(g)
    valid = q['active']
    step,b,s,agree = dict(band.base.components(q['base'],old))['fit_pair']
    candidates = dict(band.candidates(q,spec))
    linear = candidates['linear'][1]
    lo,mid,hi,_ = candidates['conditional']
    unit = q['unit']
    # Signed near endpoint of the central quantile band, truncated at zero.
    tail = np.maximum(0.,np.where(g>0.,lo,-hi))
    evidence = np.maximum(0.,abs(step)-b)
    ray = abs(q['ray'])
    learned = np.minimum(tail,evidence)
    def item(magnitude,scale,point):
        return (sign*np.maximum(0.,magnitude),0.,scale,valid),point
    yield 'fit_pair',(step,b,s,agree),step
    yield 'linear',*item(sign*linear,unit,linear)
    yield 'median',*item(sign*mid,unit,mid)
    yield 'tail',*item(tail,unit,mid)
    yield 'ray_guard',*item(np.minimum(ray,tail),np.hypot(q['sigma'],.3*unit),mid)
    yield 'learn_guard',*item(learned,s,mid)
    yield 'network_guard',*item(np.minimum(ray,learned),s,mid)


def calibration(data,weights):
    meta,rows,x,ns = data
    q = band.inputs(rows,x,ns)
    labels = band.base.targets(meta)
    cuts = {}
    for key,(d,b,s,valid),_ in proposals(q,weights):
        z = (abs(d)-b-credit(d,labels))/s
        peak = maxima(np.where(valid,z,-np.inf),ns,9)
        cuts[key] = band.base.thresholds(peak)[0]
    return cuts


def build(root):
    weights = sources()
    _,cal = band.partition(band.base.study.data(root/'Untimed','dev'))
    first = calibration(cal,weights)
    second = calibration(band.transfer.data(root/'UntimedRange','dev'),weights)
    third = calibration(changing.data(root/'UntimedChange','dev'),weights)
    original = json.loads(band.base.MODEL.read_text())['cuts']['fit_pair'][0]
    if not np.isclose(original,first['fit_pair']):
        raise ValueError('changed reference threshold')
    def worst(*tables):
        return {k:max(t[k] for t in tables) for k in METHODS}
    cuts = dict(original=first,extended=worst(first,second),changing=worst(first,third),
                combined=worst(first,second,third))
    return validate(dict(version=1,cuts=cuts))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('wrong direction model')
    for key in METHODS:
        values = np.array([spec['cuts'][k][key] for k in MODES],float)
        a,b,c,d = values
        if (not np.isfinite(values).all() or not 0.<=a<=min(b,c)
                or max(b,c)!=d):
            raise ValueError('bad calibration')
    return spec


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,indent=2,allow_nan=False)
        f.write('\n')


def estimates(q,spec,weights):
    for key,part,point in proposals(q,weights):
        for mode in MODES:
            d = lower(part,spec['cuts'][mode][key])
            adjusted = np.sign(d)*np.maximum(abs(d),np.sign(d)*point)
            yield mode,key,d,(adjusted,*part[1:])
