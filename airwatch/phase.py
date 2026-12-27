"""Compare a clock reset with both a stable phase and accumulating jitter."""
import json
from pathlib import Path

import numpy as np

from .receipt_switch import PERIOD
from .speed_gate import probability

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/phase.json'
FEATURES = ('reset','vs_stable','vs_renewal','tight','strong','jump','outlier',
            'short','abrupt','concentration','roughness','correlation')
RULES = ('reset','learned','outlier')


def integrate(z,k=5.):
    # Up to 32 samples and k=5. Marginal over a uniform circular phase.
    return np.log(np.i0(k*abs(z)))


def fixed(dt):
    """Batches of equal length. No zero padding in dt."""
    n = dt.shape[1]+1
    k = 5.
    phase = 2.*np.pi*np.cumsum(dt/PERIOD,axis=1)
    z = 1.+np.cumsum(np.exp(1j*phase),axis=1)
    cuts = np.arange(4,n-3)
    a = z[:,cuts-2]
    total = z[:,[-1]]
    b = total-a
    penalty = n*np.log(np.i0(k))
    marginal = integrate(a,k)+integrate(b,k)-penalty
    best = marginal.argmax(axis=1)
    i = np.arange(len(dt))
    switch = np.logaddexp.reduce(marginal,axis=1)-np.log(len(cuts))
    stable = integrate(total[:,0],k)-penalty
    # Gaussian random walk in phase, allowing larger changes across losses.
    # Approximate the unknown number of elapsed cycles by its nearest integer.
    # Use a wrapped density with a small uniform contamination component.
    cycles = np.maximum(1.,np.rint(dt/PERIOD))
    residual = dt-cycles*PERIOD
    sigma = np.minimum(.18,.065*np.sqrt(cycles))
    density = sum(np.exp(-.5*((residual+j*PERIOD)/sigma)**2) for j in range(-2,3))
    renewal = np.log(.02+.98*PERIOD*density/(np.sqrt(2.*np.pi)*sigma)).sum(axis=1)
    reset = switch-(np.logaddexp(stable,renewal)-np.log(2.))
    l,r = abs(a)/cuts,abs(b)/(n-cuts)
    tight = np.minimum(l,r)[i,best]
    delta = abs(np.angle(a*b.conj()))[i,best]*PERIOD/(2.*np.pi)
    peak = np.max(abs(residual)/sigma,axis=1)
    edge = abs(residual[i,cuts[best]-1])
    return np.column_stack((reset,switch-stable,switch-renewal,tight,
                            np.maximum(l,r)[i,best],delta,peak,np.min(dt,axis=1),
                            edge,abs(total[:,0])/n,np.sqrt(np.mean(residual**2,axis=1)),
                            np.mean(residual[:,1:]*residual[:,:-1],axis=1)/.065**2))


def features(gaps):
    dt = np.asarray(gaps,float)
    if (dt.ndim!=2 or dt.shape[1]!=31 or not np.isfinite(dt).all()
            or (dt<0.).any() or (dt.sum(axis=1)>18.0001).any()
            or ((dt[:,:-1]==0.) & (dt[:,1:]!=0.)).any()):
        raise ValueError('expected 31 right-padded intervals over at most 18 seconds')
    count = (dt>0.).sum(axis=1)
    out = np.zeros((len(dt),len(FEATURES)))
    for m in np.unique(count[count>=7]):
        use = count==m
        out[use] = fixed(dt[use,:m])
    return out


def evidence(x,model):
    if x.ndim!=2 or x.shape[1]!=len(FEATURES) or not np.isfinite(x).all():
        raise ValueError('invalid clock evidence')
    # Less than eight stamps produce an all-zero feature row. A valid
    # row always has a strictly positive minimum interval.
    valid = x[:,FEATURES.index('short')]>0.
    return {k:np.where(valid,v,-np.inf) for k,v in (
        ('reset',x[:,0]),('learned',probability(x,model)),('outlier',x[:,6]))}


def check(spec):
    if spec['features']!=list(FEATURES) or spec['version']!=1:
        raise ValueError('wrong clock model')
    for k in ('mean','sd','coef'):
        v = np.asarray(spec['model'][k],float)
        if v.shape!=(len(FEATURES),) or not np.isfinite(v).all() or (k=='sd' and (v<=0.).any()):
            raise ValueError('invalid coefficients')
    if not all(np.isfinite(float(spec['cuts'][k])) for k in RULES) or not np.isfinite(
            float(spec['model']['intercept'])):
        raise ValueError('invalid threshold or intercept')
    return spec


def load(path=MODEL):
    return check(json.loads(path.read_text(encoding='utf8')))
