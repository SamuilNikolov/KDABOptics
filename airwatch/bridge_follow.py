"""Revisit one frozen optical comparison using only newly released linked fixes."""
import numpy as np

from .anchor_floor import projection

HORIZONS = (1.5,3.5,6.)
LIMIT = 7
MOTION = ('dt','speed_change','alignment_loss','chord_error','interval_error',
          'cross_motion','normal_velocity','turn_error')
VISION = ('ray_change','normalized_change','unexplained','normalized_unexplained',
          'later_sigma','later_lever','transported')
WIDTH = len(MOTION)+len(VISION)


def revisit(rows,release,ns,end,index,horizon):
    """Use only elapsed release times to enforce a deadline, never as regressors.

    For archived linked rows the local clock has an unknown, per-history offset.
    An unlinked row has no reliable clock and immediately ends the comparison.
    """
    if (horizon not in HORIZONS or release.shape!=(len(rows),)
            or ns.ndim!=1 or (ns<0).any() or ns.sum()!=len(rows)
            or index.ndim!=1 or end.shape!=index.shape
            or (index<0).any() or (index>=len(ns)).any()):
        raise ValueError('invalid revision inputs')
    stop = np.cumsum(ns)[index]
    if ((end>=stop)|(end<stop-ns[index])).any():
        raise ValueError('candidate outside its history')
    direct,sigma,speed,active = projection(rows)
    if not active[end].all() or not np.isfinite(release[end]).all():
        raise ValueError('invalid original candidate')
    ray = direct+.25*speed
    t,p,v = rows[:,2],rows[:,3:6],rows[:,6:9]
    direction = v/np.maximum(.1,speed[:,None])
    def dot(a,b):
        return (a*b).sum(1)
    def norm(a):
        return np.linalg.norm(a,axis=1)
    values = np.zeros((len(end),LIMIT,WIDTH))
    count = np.zeros(len(end),int)
    last = end.copy()
    alive = np.arange(len(end))
    displacement = np.zeros((len(end),3))
    for k in range(LIMIT):
        alive = alive[end[alive]+k+1<stop[alive]]
        if not len(alive):
            break
        j = end[alive]+k+1
        dt = t[j]-t[j-1]
        same = (active[j]&(rows[j,1]==0.)&(dt>=.25)&(dt<=3.25)
                &(dot(direction[end[alive]],direction[j])>.96)
                &(dot(direction[j-1],direction[j])>.96))
        alive = alive[same]
        j = j[same]
        lag = release[j]-release[end[alive]]
        use = (lag<=horizon+1.e-9)&(release[j]>=release[j-1])
        alive = alive[use]
        if not len(alive):
            break
        a,j = end[alive],j[use]
        u = direction[a]
        dv = v[j]-v[a]
        normal = dv-dot(dv,u)[:,None]*u
        step = (p[j]-p[j-1]-.5*(t[j]-t[j-1])[:,None]*(v[j]+v[j-1])
                +.25*(v[j]-v[j-1]))
        displacement[alive] += step
        along = dot(displacement[alive],u)
        lateral = displacement[alive]-along[:,None]*u
        optical = ray[j]-ray[a]
        scale = np.hypot(sigma[a],sigma[j])
        diff = optical-along
        values[alive,k] = np.column_stack((
            t[j]-t[a],speed[j]-speed[a],1.-dot(direction[j],u),along,
            dot(step,u),norm(lateral),norm(normal),dot(normal,lateral),
            optical,optical/scale,diff,diff/scale,sigma[j],rows[j,13],ray[j]-along))
        count[alive] += 1
        last[alive] = j
    return dict(count=count,last=last,values=values)


def predictors(view,method):
    """Keep the same samples and horizon for each ablation."""
    v = view['values']
    n = view['count']
    if method=='schedule':
        x = v[:,:,:1]
    elif method=='motion':
        x = v[:,:,:len(MOTION)]
    elif method=='optical':
        x = v[:,:,[0,len(MOTION),len(MOTION)+1,WIDTH-3,WIDTH-2]]
    elif method=='fused':
        x = v
    else:
        raise ValueError('unknown revision method')
    latest = x[np.arange(len(n)),np.maximum(0,n-1)]
    avg = x.sum(1)/np.maximum(n,1)[:,None]
    return np.arcsinh(np.column_stack((n,x[:,0],latest,avg)))
