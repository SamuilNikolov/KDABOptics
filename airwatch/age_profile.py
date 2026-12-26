"""Screen a backward discrepancy for an age change affecting velocity as well.

A positive contrast favors current velocity with a spatial residual.
The two penalized fits are diagnostics, not calibrated posterior odds.
"""
import numpy as np

METHODS = ('linear','piecewise','camera','robust','cross')


def basis(t,knots):
    """Continuous piecewise-linear velocity and its exact integral from zero."""
    t = np.asarray(t,float)
    h = np.maximum(0.,t[:,None]-knots)
    h0 = np.maximum(0.,-knots)
    return (np.column_stack((np.ones(len(t)),t,h-h0)),
            np.column_stack((t,.5*t*t,.5*(h*h-h0*h0)-t[:,None]*h0)))


def least_squares(x,y,prior,robust=False):
    # The first three velocity components have a flat prior.
    normal = x.T@x+np.diag(prior*prior)
    params = np.linalg.solve(normal,x.T@y)
    residual = x@params-y
    if robust:
        for _ in range(3):
            w = 1./np.maximum(1.,abs(residual)/1.8)
            params = np.linalg.solve((x.T*w)@x+np.diag(prior*prior),(x.T*w)@y)
            residual = x@params-y
        loss = residual**2-np.maximum(0.,abs(residual)-1.8)**2
    else:
        loss = residual**2
    return float(loss.sum()+np.sum((prior*params)**2))


def inputs(first,update,audit):
    k,n = first['before'],update['n']
    fixes,views = audit['fixes'][:n],audit['views'][:n]
    if len(fixes)!=n or len(views)!=n or not 3<=k<=n-3:
        raise ValueError('invalid history')
    stamps,positions,velocity = (np.asarray(a,float) for a in zip(*fixes,strict=True))
    t = stamps-stamps[k-1]
    anchor = positions[k-1]-np.asarray(audit['eye'],float)
    if (not np.isfinite(t).all() or not np.isfinite(velocity).all() or
            not np.isfinite(anchor).all() or np.any(np.diff(t)<=0.)):
        raise ValueError('invalid input')
    length = np.linalg.norm(velocity,axis=1)
    if length.min()<8. or length.max()>90.:
        raise ValueError('invalid speed')
    axis = velocity.mean(axis=0)
    if np.linalg.norm(axis)<1.:
        raise ValueError('inconsistent heading')
    axis /= np.linalg.norm(axis)
    # Only the proposed step size, its split and observed speed determine
    # the alternative epoch. No truth timestamps or test profile labels.
    lag = float(np.clip(-update['estimate_m']/first['speed'],-.9,.9))
    usable = [a for a in views if a is not None]
    if len(usable)<4:
        raise ValueError('need four optical observations')
    exposure = np.array([a[0] for a in usable])-stamps[k-1]
    ray = np.array([a[1] for a in usable],float)
    if (not np.isfinite(exposure).all() or not np.isfinite(ray).all() or
            np.max(abs(np.linalg.norm(ray,axis=1)-1.))>1e-5):
        raise ValueError('invalid optical support')
    return t,k,velocity,axis,anchor,exposure,ray,lag


def contrasts(first,update,audit):
    t,k,v,axis,anchor,exposure,ray,lag = inputs(first,update,audit)
    knots = np.arange(-10.,12.,2.)
    knots = knots[(knots>t.min()+.5)&(knots<t.max()-.5)]
    # A shared unknown position at the last pre-step epoch is softly
    # constrained in 3D. No post-step positions enter the bearing equations.
    _,integrated = basis(exposure,knots)
    scale = np.hypot(.7,.0004*np.linalg.norm(anchor))
    rhs = -(ray@anchor)/scale
    camera = np.column_stack(((integrated[:,:,None]*ray[:,None,:]).reshape(len(ray),-1),
                              ray,ray@v[k-1]))/scale
    y = v.ravel()/.55
    prior = np.repeat([0.,1./4.]+[1./1.2]*len(knots),3)
    cp = np.r_[prior,np.full(3,1./5.),1./.12]
    target = np.r_[y,rhs]
    y_cross = ((v-(v@axis)[:,None]*axis)/.55).ravel()
    def fit(age):
        b,_ = basis(t-age*(np.arange(len(t))>=k),knots)
        x = np.kron(b,np.eye(3))/.55
        fused = np.vstack((np.pad(x,((0,0),(0,4))),camera))
        return np.array([least_squares(x[:,:6],y,prior[:6]),
                         least_squares(x,y,prior),
                         least_squares(fused,target,cp),
                         least_squares(fused,target,cp,True),
                         least_squares(x,y_cross,prior)])
    baseline = fit(0.)
    alternate = fit(lag)
    return dict(zip(METHODS,(alternate-baseline).tolist(),strict=True))
