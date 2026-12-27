"""How much of a known increase in displacement survives at the same decision?"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_size as model
from .age_results import ratio
from .bridge_size_results import flags
from .receiver_results import save


def common(a,b,first,second):
    ta,tb = model.label(first,a[0]),model.label(second,b[0])
    fa,fb = flags(first,ta),flags(second,tb)
    if not np.array_equal(fa['controls'],fb['controls']):
        raise ValueError('changed control decisions')
    index,i,j = np.intersect1d(first['index'],second['index'],return_indices=True)
    ra,rb = a[1][first['end'][i]],b[1][second['end'][j]]
    # Require the same comparison time, exposure, reported velocity and ray
    # normal at release. No demand that earlier link histories be identical.
    match = (ra[:,2]==rb[:,2])&(ra[:,6:]==rb[:,6:]).all(1)
    keep = fa['supported'][i]&fb['supported'][j]
    change = ta['y'][i]-tb['y'][j]
    use = keep&match
    if (change[use]<=0.).any():
        raise ValueError('non-increasing paired target')
    return dict(a=i[use],b=j[use],index=index[use],actual=change[use],
                shared=int(keep.sum()),n_a=int(fa['supported'].sum()),n_b=int(fb['supported'].sum()))


def contrast(pairs,pa,pb):
    delta = pa[pairs['a']]-pb[pairs['b']]
    actual = pairs['actual']
    def blocks(x):
        return np.bincount(pairs['index']//(12*10*27),weights=x,minlength=10)
    count = blocks(np.ones(len(delta)))
    out = dict(held_supported=pairs['n_a'],large_supported=pairs['n_b'],
               shared=pairs['shared'],same_release=len(delta))
    for name,val in (('actual_m',actual),('inferred_m',delta),('mae_m',abs(delta-actual))):
        out[name],out[name+'_se'] = ratio(blocks(val),100.*count)
    out['response_pct'],out['response_se'] = ratio(blocks(delta),blocks(actual))
    out['nonpositive'] = int((delta<=0.).sum())
    return out


def results(root,spec,models):
    a,b = (model.study.data(root,panel) for panel in ('held','large'))
    for (policy,first),(key,second) in zip(model.extract(a,models),model.extract(b,models),strict=True):
        if policy!=key:
            raise ValueError('different first-alert policies')
        pairs = common(a,b,first,second)
        pa,pb = [model.estimates(f,spec['fit'][policy])[0] for f in (first,second)]
        for name in model.METHODS:
            yield dict(policy=policy,method=name,**contrast(pairs,pa[name],pb[name]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    save(a.out,results(a.root,spec,model.detectors()))
