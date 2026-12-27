"""Propagate past image residuals to the latest 1 Hz API report without a sample clock."""
import numpy as np

from .anchor_floor import projection
from .split_scan_model import owners

LAGS = (1,3,7)
MAX_AGE = 1.8
COLUMNS = ('level','optical','rms','sigma','total','prior','delta','span','count',
           'effective','sigma_optical','slope','speed','turn','max_gap','max_step',
           'min_step','signal','coherence','relative','age_floor','age_ceiling',
           'signed_min','mean_step')


def endpoint(level,speed,age=MAX_AGE):
    """Nearest signed value over an assumed additional state age in [0, age]."""
    if (not np.isfinite(age) or age<0. or np.any(speed<0.) or
            not np.isfinite(level).all() or not np.isfinite(speed).all()):
        raise ValueError('invalid age envelope')
    return np.maximum(level,0.)+np.minimum(level+age*speed,0.)


def features(rows,ns):
    if ns.ndim!=1 or (ns<0).any() or ns.sum()!=len(rows):
        raise ValueError('inconsistent linked rows')
    direct,sigma,speed,active = projection(rows)
    # A nominal age removes a constant phase. Neither the actual sample epoch
    # nor the occurrence of a hidden change is available here.
    ray = direct+.25*speed
    t,p,v = rows[:,2],rows[:,3:6],rows[:,6:9]
    direction = v/np.maximum(.1,speed[:,None])
    idx = np.arange(len(rows))
    group = owners(ns)
    valid = active.copy()
    w = 1./sigma**2
    norm,sum2 = w.copy(),w*w
    weighted,square = w*ray,w*ray**2
    total,span,count,prior,change,turn,gap,latest = np.zeros((8,len(rows)))
    biggest,smallest = np.zeros((2,len(rows)))
    vectors = []
    for lag in range(1,max(LAGS)+1):
        a = np.maximum(idx-lag,0)
        b = np.maximum(idx-lag+1,0)
        dt = t[b]-t[a]
        alignment = (direction*direction[a]).sum(1)
        valid &= ((idx>=lag)&(group[a]==group)&active[a]&(rows[b,1]==0.)
                  &(dt>=.25)&(dt<=4.5)&(alignment>.96))
        residual = p[b]-p[a]-.5*dt[:,None]*(v[a]+v[b])
        step = (residual*direction).sum(1)+.25*(speed[b]-speed[a])
        if lag==1:
            latest = np.where(valid,step,0.)
        total += np.where(valid,step,0.)
        count += valid
        span = np.where(valid,t-t[a],span)
        prior = np.where(valid,ray[a],prior)
        change = np.where(valid,speed-speed[a],change)
        turn = np.where(valid,np.maximum(turn,1.-alignment),turn)
        gap = np.where(valid,np.maximum(gap,dt),gap)
        biggest = np.where(valid,np.maximum(biggest,step),biggest)
        smallest = np.where(valid,np.minimum(smallest,step),smallest)
        # The old bearing provides a measured start for this implied endpoint.
        # Discount long propagation rather than treating the rays as independent.
        value = ray[a]+total
        weight = np.where(valid,1./(sigma[a]**2+(1.5*span)**2),0.)
        norm += weight
        sum2 += weight**2
        weighted += weight*value
        square += weight*value**2
        if lag not in LAGS:
            continue
        level = weighted/norm
        scatter = np.sqrt(np.maximum(0.,square/norm-level**2))
        effective = norm**2/sum2
        unit = np.sqrt(1./norm+9.+(.09*speed)**2+.25*scatter**2)
        velocity = np.maximum(speed,8.)
        low = endpoint(level,speed)
        values = (level,ray,scatter,unit,total,prior,latest,span,count,effective,sigma,
                  change,velocity,turn,gap,biggest,smallest,level/unit,
                  (ray-level)/unit,total/velocity,level/velocity,
                  level/velocity+MAX_AGE,low,total/np.maximum(1.,count))
        vectors.append(np.arcsinh(np.column_stack(values)))
    usable = active&(count>=1)
    return dict(x=np.column_stack(vectors),speed=speed,ray=ray,sigma=sigma,
                level=level,unit=unit,step=total,span=span,valid=usable,
                count=count,endpoint=low)
