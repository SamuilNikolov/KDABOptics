"""Causal smoothing of noisy observed position age before camera linkage."""
from math import isfinite,log

import numpy as np

from .epoch_shift import HISTORY,GAP

RULES = ('direct','smooth','mixture')


class Age:
    """Gaussian mixture over the latest age change and unknown clock noise."""
    def __init__(self,rule):
        if rule not in RULES:
            raise ValueError('unknown age filter')
        self.rule = rule
        self.history = []
        self.previous = None
        self.value = None

    def update(self,epoch,stamp):
        if (not isfinite(epoch) or not isfinite(stamp)
                or self.previous is not None and epoch<=self.previous):
            raise ValueError('expected increasing comparison times and finite samples')
        age = epoch-stamp
        if not -.75<=age<=2.:
            return None
        if self.previous is not None and epoch-self.previous>GAP:
            self.history.clear()
            self.value = None
        self.previous = epoch
        self.history = (self.history+[age])[-HISTORY:]
        if self.rule=='mixture':
            self.value = mixture(self.history)
        elif self.rule=='smooth' and self.value is not None:
            self.value += .45*(age-self.value)
        else:
            self.value = age
        return stamp if self.rule=='direct' else epoch-self.value


def mixture(history):
    """Posterior mean age allowing zero or one change in the available suffix."""
    x = np.asarray(history,float)
    if (x.ndim!=1 or not 1<=len(x)<=HISTORY or not np.isfinite(x).all()
            or (x<-.75).any() or (x>2.).any()):
        raise ValueError('invalid observed ages')
    n = len(x)
    between = .55**2
    within = .12**2
    noise = np.array([.05,.20,.50])[:,None]**2
    var = within+noise
    k = np.arange(n)
    z = np.r_[0.,np.cumsum(x-.70)]
    sq = np.r_[0.,np.cumsum((x-.70)**2)]
    def segment(count,total,squares):
        denom = var+between*count
        evidence = -.5*(np.log(denom/var)+(squares-between*total**2/denom)/var)
        return evidence,.70+between*total/denom
    before,_ = segment(k,z[k],sq[k])
    after,level = segment(n-k,z[-1]-z[k],sq[-1]-sq[k])
    prior = np.where(k==0,log(.5),log(.5/max(1,n-1)))
    likelihood = before+after-.5*n*np.log(var)+prior
    mass = np.exp(likelihood-likelihood.max())
    conditional = level+within/var*(x[-1]-level)
    return float((mass*conditional).sum()/mass.sum())
