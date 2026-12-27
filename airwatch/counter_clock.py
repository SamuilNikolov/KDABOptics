"""First-step camera check with two optional position timing channels."""
import numpy as np

from . import relative_clock as model

METHODS = ('primary','counter','average','consensus','veto','strict','loose')
THRESHOLDS = {'veto':.25,'strict':.15,'loose':.35}


def agreement(a,b,tolerance):
    if (a.ndim!=1 or b.shape!=a.shape or np.isinf(a).any() or np.isinf(b).any()
            or not np.isfinite(tolerance) or tolerance<=0.):
        raise ValueError('invalid clock pair')
    # Check elapsed time only. Absolute origins need not agree.
    diff = np.diff(a)-np.diff(b)
    return np.r_[False,abs(diff)<=tolerance+1.e-9][:len(a)]


def paired(rows,ns,a,b,spec):
    """Yield one causal score per release for each arbitration rule."""
    if len(a)!=len(rows) or len(b)!=len(rows):
        raise ValueError('misaligned clocks')
    checks = {key:agreement(a,b,limit) for key,limit in THRESHOLDS.items()}
    def score(tag):
        first = next(model.windows(rows,ns,tag))
        end = first[1]
        _,z,d = next(item for item in model.candidates(first,spec['weights'])
                     if item[0]=='learn')
        result = np.zeros((2,len(rows)))
        result[:,end] = z,d
        return result
    x,y = score(a),score(b)
    z,d = score(.30*a+.70*b)
    ix = np.arange(len(rows))
    yield 'primary',ix,*x
    yield 'counter',ix,*y
    yield 'average',ix,z,d
    same = x[1]*y[1]>0.
    yield 'consensus',ix,np.where(same,np.minimum(x[0],y[0]),0.),.30*x[1]+.70*y[1]
    for name,valid in checks.items():
        yield name,ix,np.where(valid,z,0.),d
