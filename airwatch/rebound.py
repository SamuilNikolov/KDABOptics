"""Marginalize temporary and persistent state-age changes on linked prefixes."""
import numpy as np

from .epoch_shift import GAP,HISTORY
from .rebound_trials import FIELDS
from .velocity_fit import integral

POLICIES = ('plain','brief','mixed')
FEATURES = ('distance','log_ratio','uncertainty','agreement','peak','return_mass',
            'lasting_mass','leverage','gain','aligned','level','contrast','noise','speed')
# Prior over constant timing, a bounded episode, and a sustained timing change.
PRIORS = np.array([[1.,0.,0.],[.25,.75,0.],[.25,.40,.35]])


def age_bank(t,speed):
    """Timing columns in metres per increment. Include partial episodes at both ends."""
    n = len(t)
    i,j = np.triu_indices(n+1,1)
    # An episode need only fit the observed support inside its boundaries.
    keep = (t[j-1]-t[i]<=5.) & ((i>0)|(j<n))
    inside = (np.arange(n)>=i[keep,None]) & (np.arange(n)<j[keep,None])
    lasting = np.arange(n)>=np.arange(1,n)[:,None]
    lag = np.array([-.75,-.60,-.45,-.30,-.15,.15,.30,.45,.60,.75])
    columns = [np.zeros((1,n-1))]
    for mask in (inside,lasting):
        base = np.diff(mask*speed,axis=1)
        columns.append((base[:,None,:]*lag[None,:,None]).reshape(-1,n-1))
    group = np.repeat(np.arange(3),list(map(len,columns)))
    return np.vstack(columns),group


def marginal(t,speed,increment,precision):
    """Integrate a Gaussian displacement analytically for every timing and split.

    The null has the identical timing bank. A single permanent displacement
    adds one impulse in first differences, with a centered 35 m Gaussian prior.
    No absolute trajectory coordinate enters this calculation.
    """
    bank,group = age_bank(t,speed)
    prior = PRIORS[:,group]/np.bincount(group)[group]
    k = np.arange(1,len(t)-2)
    residual = increment-bank
    rhs = residual@precision
    log_null = -.5*(rhs*residual).sum(1)
    var = 1./(precision.diagonal()[k]+1./35.**2)
    mean = rhs[:,k]*var
    joint = (log_null[:,None]+.5*(mean*rhs[:,k]+np.log(var/35.**2))-np.log(len(k)))
    out = []
    for weights in prior:
        good = weights>0.
        log_w = np.log(weights[good])
        null = np.logaddexp.reduce(log_null[good]+log_w)
        values = joint[good]+log_w[:,None]
        scale = values.max()
        mass = np.exp(values-scale)
        total = mass.sum()
        mass /= total
        mu = mean[good]
        d = (mass*mu).sum()
        sd = np.sqrt((mass*(var+(mu-d)**2)).sum())
        peaks = mass.sum(axis=0)
        mode = int(peaks.argmax())
        categories = np.bincount(group[good],weights=mass.sum(axis=1),minlength=3)
        out.append((int(k[mode]+1),[d,scale+np.log(total)-null,sd,
                                    (mass*(d*mu>0.)).sum(),peaks[mode],
                                    categories[1],categories[2]]))
    return out


def corroborate(k,d,route,direct,lever,noise):
    """Compare observed rays to the integrated flight path and a shifted path."""
    amount = abs(d)*lever[k:]
    change = np.sign(d)*(np.median(route[:k])-route[k:])
    gain = (abs(change-amount)-abs(change))/noise[k:]
    signed = np.sign(d)*direct/noise
    level = np.median(signed[k:])
    return [np.median(amount/noise[k:]),np.median(gain),np.mean(gain>0.),
            level,level-np.median(signed[:k]),np.median(abs(change)/noise[k:])]


def fit(x):
    """One contiguous suffix ending at the current released fix, oldest first."""
    if (x.ndim!=2 or x.shape[1]!=len(FIELDS) or not 5<=len(x)<=HISTORY
            or not np.isfinite(x).all() or np.any(x[:,0]!=1.) or np.any(x[1:,1]!=0.)):
        raise ValueError('invalid linked history')
    t,p,v = x[:,2],x[:,3:6],x[:,6:9]
    exposure,q,lever = x[:,9],x[:,10:13],x[:,13]
    dt = np.diff(t)
    axis = v.mean(axis=0)
    length = np.linalg.norm(v,axis=1)
    if (dt.min()<.25 or dt.max()>GAP or length.min()<8. or length.max()>90.
            or np.linalg.norm(axis)<1.):
        return None
    axis /= np.linalg.norm(axis)
    speed = v@axis
    if np.any(speed<.94*length):
        return None
    if (np.any(abs(np.linalg.norm(q,axis=1)-1.)>1.e-4)
            or np.any(lever<0.) or np.any(lever>1.00001)):
        raise ValueError('invalid camera geometry')
    op = integral(t)
    travel = op@v
    residual = np.diff(((p-p[0])-travel)@axis)
    tau = abs(t[:,None]-t)
    cov = 9.*np.exp(-tau/1.9)+np.outer(speed,speed)*(.05**2+.09**2*np.exp(-tau/.52))
    cov += .45**2*np.outer(t-t[0],t-t[0])+.5**2*(op@op.T)
    eye = np.eye(len(t)-1)
    precision = np.linalg.solve(np.diff(np.diff(cov,axis=0),axis=1)+.01*eye,eye)
    fits = marginal(t,speed,residual,precision)
    adjust = (exposure-t)[:,None]*v
    route = ((p[0]+travel+adjust)*q).sum(1)
    direct = ((p+adjust)*q).sum(1)
    noise = np.hypot(.5,.00035*np.linalg.norm(p,axis=1))
    return np.array([stats+corroborate(k,stats[0],route,direct,lever,noise)+[speed.mean()]
                     for k,stats in fits])


def prefixes(x):
    if x.ndim!=2 or x.shape[1]!=len(FIELDS) or not np.isfinite(x).all():
        raise ValueError('invalid rows')
    start = 0
    for i,row in enumerate(x):
        if not row[0]:
            start = i+1
        elif row[1]:
            start = i
        if i+1-start>=5:
            values = fit(x[max(start,i+1-HISTORY):i+1])
            if values is not None:
                yield i,values
