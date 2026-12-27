"""Causal one- and two-boundary fits for a single optically linked track."""
from math import sqrt

import numpy as np

from .age_bridge import contrast
from .epoch_shift import GAP,HISTORY
from .velocity_fit import integral

FIELDS = ('distance','speed','sigma','z','scatter','advantage','boundary','pre','post',
          'extra','other','separation','accel','bend','clock','projection','level','change',
          'path_gain','optical_noise','alignment')


def search(t,p,v):
    """Whiten displacement increments once, then solve one- and two-impulse fits.

    An instantaneous displacement contributes to one increment. The candidate
    set requires two observations at each outer end. There can be just one
    observation between two changes.
    """
    n = len(t)
    if not 4<=n<=HISTORY or p.shape!=(n,3) or v.shape!=p.shape or t.shape!=(n,):
        raise ValueError('invalid history dimensions')
    if not all(np.isfinite(a).all() for a in (t,p,v)):
        raise ValueError('nonfinite observations')
    dt = np.diff(t)
    length = np.linalg.norm(v,axis=1)
    axis = v.mean(axis=0)
    if (dt.min()<.25 or dt.max()>GAP or length.min()<8. or length.max()>90.
            or np.linalg.norm(axis)<1.):
        return []
    speed = v@(axis/np.linalg.norm(axis))
    if np.any(speed<.94*length):
        return []
    op = integral(t)
    residual = np.diff((p-p[0])@(axis/np.linalg.norm(axis))-op@speed)
    tau = np.abs(t[:,None]-t)
    cov = 9.*np.exp(-tau/1.9)+np.outer(speed,speed)*(.05**2+.09**2*np.exp(-tau/.52))
    cov += .45**2*np.outer(t-t[0],t-t[0])+.5**2*(op@op.T)
    cov = np.diff(np.diff(cov,axis=0),axis=1)+.01*np.eye(n-1)
    precision = np.linalg.solve(cov,np.eye(n-1))
    rhs = precision@residual
    diag = precision.diagonal()
    idx = np.arange(1,n-2)
    strength = rhs**2/diag
    single = int(idx[strength[idx].argmax()])
    total = residual@rhs
    # Continuous alternatives include a speed error starting or ending
    # anywhere between observations.
    ramps = np.tril(np.ones((n-1,n-1)))*dt[:,None]
    ramps = np.column_stack((ramps,dt[:,None]-ramps[:,1:]))
    trend = np.max((ramps.T@rhs)**2/np.sum(ramps*(precision@ramps),axis=0))
    rows = []
    def record(i,d,s,explained,extra=0.,other=0.,gap=0.):
        if abs(d)<7. or abs(d/s)<1.6:
            return
        rows.append(dict(distance=d,speed=.5*(speed[i]+speed[i+1]),sigma=s,z=abs(d)/s,
                         scatter=max(0.,total-explained)/(n-(3 if extra else 2)),
                         advantage=explained-trend,boundary=np.sign(d)*residual[i],
                         pre=i+1,post=n-i-1,extra=extra,other=np.sign(d)*other,separation=gap))
    record(single,rhs[single]/diag[single],1./sqrt(diag[single]),strength[single])
    if len(idx)<2:
        return rows
    a,b = np.triu_indices(len(idx),1)
    left,right = idx[a],idx[b]
    xy = precision[left,right]
    det = diag[left]*diag[right]-xy**2
    dl = (diag[right]*rhs[left]-xy*rhs[right])/det
    dr = (diag[left]*rhs[right]-xy*rhs[left])/det
    power = dl*rhs[left]+dr*rhs[right]
    best = int(power.argmax())
    extra = power[best]-strength[single]
    if extra>=4.:
        i,j = left[best],right[best]
        gap = t[j+1]-t[i+1]
        record(i,dl[best],sqrt(diag[j]/det[best]),power[best],extra,dr[best],gap)
        record(j,dr[best],sqrt(diag[i]/det[best]),power[best],extra,dl[best],gap)
    return rows


def candidates(buffer,rays):
    """Use only the contiguous linked suffix with actual delivered bearings."""
    if len(buffer)!=len(rays) or len(buffer)>HISTORY:
        raise ValueError('desynchronized camera support')
    if len(buffer)<4 or buffer[-1][1] is None:
        return []
    key = buffer[-1][1]
    start = len(buffer)
    while start and buffer[start-1][1]==key and rays[start-1] is not None:
        start -= 1
    if len(buffer)-start<4:
        return []
    fixes = [f for f,_,_ in list(buffer)[start:]]
    t = np.array([f.t for f in fixes])
    p = np.array([f.point for f in fixes])-np.asarray(key[0][2])
    v = np.array([f.speed for f in fixes])
    rows = search(t,p,v)
    if not rows:
        return []
    exposure,q,lever = (np.asarray(a,float) for a in zip(*list(rays)[start:],strict=True))
    if not all(np.isfinite(x).all() for x in (q,exposure,lever)) or np.any(lever<0.):
        raise ValueError('invalid projected bearing')
    travel = integral(t)@v
    adjust = (exposure-t)[:,None]*v
    direct = ((p+adjust)*q).sum(axis=1)
    noise = np.hypot(.50,.00035*np.linalg.norm(p,axis=1))
    for r in rows:
        k,d = r['pre'],r['distance']
        sign = np.sign(d)
        # Reported points after the reference are excluded from this route.
        route = travel+adjust+(p[k-1]-travel[k-1])
        smooth = (route*q).sum(axis=1)
        amount = abs(d)*lever[k:]
        change = sign*(np.median(smooth[:k])-smooth[k:])
        gain = (abs(change-amount)-abs(change))/noise[k:]
        level = sign*np.median(direct[k:]/noise[k:])
        delta = level-sign*np.median(direct[:k]/noise[:k])
        comp,a,b = contrast(t,v,k,float(np.clip(-d/r['speed'],-.9,.9)))
        r.update(accel=a,bend=b,clock=comp[1],projection=np.median(amount/noise[k:]),
                 level=level,change=delta,path_gain=np.median(gain),
                 optical_noise=np.median(abs(change)/noise[k:]),alignment=np.mean(gain>0.))
    return rows
