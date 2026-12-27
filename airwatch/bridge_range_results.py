"""Held first-candidate estimates by amount, context, and calibration range."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_range as model
from . import bridge_size_pairs as pairs
from . import bridge_size_results as earlier
from .receiver_results import save

BANDS = ('fixed','group')
CALIBRATIONS = ('original','wide','worst')


def subsets(panel,n):
    if panel=='broad':
        idx = np.arange(n)
        if n!=120*10*9:
            raise ValueError('incomplete broad test')
        yield from earlier.subsets('large',n)
        for slot,(lo,hi) in enumerate(model.broad.BINS):
            yield f'{int(lo)}_{int(hi)}',idx//90%4==slot
    else:
        yield 'all',np.ones(n,bool)


def radius(spec,method,calibration,band):
    if calibration not in CALIBRATIONS or band not in BANDS:
        raise ValueError('unknown allowance')
    if calibration=='worst':
        return max(spec['cuts'][source][method][band] for source in CALIBRATIONS[:2])
    return spec['cuts'][calibration][method][band]


def evaluate(panel,ds,spec,models,old):
    f,t = model.observations(ds,models)
    status = earlier.flags(f,t)
    p = model.estimates(f,spec['weights'])
    ref,width = model.base.estimates(f,old['fit']['expanded'])
    for k in model.LEARNED:
        if not np.allclose(ref[k],p['original_'+k],rtol=0.,atol=1.e-6):
            raise ValueError('previous fit did not reproduce')
    amounts,bands = [],[]
    for key,point in p.items():
        for name,mask in subsets(panel,len(status['controls'])):
            stats = earlier.aggregate(f,t,status,mask,point,ref['projected'])
            vs = earlier.aggregate(f,t,status,mask,point,p['midpoint'])
            for k in ('gain_m','gain_m_se','yield_pp','yield_diff_se'):
                stats['midpoint_'+k] = vs[k]
            amounts.append(dict(panel=panel,method=key,subset=name,**stats))
        for calibration in CALIBRATIONS:
            for band in BANDS:
                pad = radius(spec,key,calibration,band)
                out = earlier.coverage(f,t,status,point,point-pad,point+pad)
                bands.append(dict(panel=panel,method=key,calibration=calibration,band=band,**out))
    lo,hi = model.base.envelope(f,ref['projected'],width,old['calibration']['expanded'])
    bands.append(dict(panel=panel,method='original_projected',calibration='prior',
                      band='envelope',**earlier.coverage(f,t,status,ref['projected'],lo,hi)))
    return amounts,bands


def paired(root,spec,models):
    a,b = (model.base.study.data(root,k) for k in ('held','large'))
    f,_ = model.observations(a,models)
    g,_ = model.observations(b,models)
    group = pairs.common(a,b,f,g)
    pa,pb = [model.estimates(inputs,spec['weights']) for inputs in (f,g)]
    for key in model.METHODS:
        yield dict(method=key,**pairs.contrast(group,pa[key],pb[key]))


def results(root,spec,models,transfer):
    def datasets():
        if not transfer:
            yield 'broad',model.broad.data(root,'held')
        yield from earlier.panels(root,transfer)
    old = model.base.validate(json.loads(model.base.MODEL.read_text()))
    points,bands = [],[]
    for panel,ds in datasets():
        a,b = evaluate(panel,ds,spec,models,old)
        points.extend(a)
        bands.extend(b)
    return points,bands


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('bands',type=Path)
    p.add_argument('--train',action='store_true')
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--paired',type=Path)
    p.add_argument('--transfer',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    spec = model.validate(json.loads(a.model.read_text()))
    models = model.base.detectors()
    amounts,intervals = results(a.root,spec,models,a.transfer)
    save(a.out,amounts)
    save(a.bands,intervals)
    if a.paired:
        save(a.paired,paired(a.root,spec,models))
