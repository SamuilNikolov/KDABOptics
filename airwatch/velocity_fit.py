"""Estimate a persistent speed error using either reports or independent image motion."""
import numpy as np

METHODS = ('raw','slope','weak','optical','combined','agree')


def integral(t):
    n = len(t)
    op = np.zeros((n,n))
    j = np.arange(n-1)
    op[j+1,j] = op[j+1,j+1] = .5*np.diff(t)
    return np.cumsum(op,axis=0)


def optical(t,p,v,u,k,op,views,eye):
    """Profile out anchor error in 3D before estimating projected speed drift."""
    hit = np.array([i for i,view in enumerate(views) if view is not None],int)
    if (hit<k).sum()<2 or (hit>=k).sum()<3:
        return 0.,0.
    times = np.array([views[i][0] for i in hit])
    rays = np.array([views[i][1] for i in hit])
    # Project at exposure time from just one pre-step position. No later
    # positions, including those suspected of shifting, enter this fit.
    h = op[hit]-op[k-1]
    h[np.arange(len(hit)),hit] += times-t[hit]
    route = p[k-1]-eye+h@v
    y = np.sum(route*rays,axis=1)
    direction = np.sum((h@u)*rays,axis=1)
    ranges = np.linalg.norm(route,axis=1)
    dt = np.abs(times-t[k-1])
    cov = np.diag(.4**2+(.00035*ranges)**2+.04*dt)
    cov += 5.**2*(rays@rays.T)+.5**2*(h@h.T)*(rays@rays.T)
    cov += .09**2*np.outer(rays@v[k-1],rays@v[k-1])
    weights = np.linalg.solve(cov,direction)
    return float(weights@y),max(0.,float(weights@direction))


def fit(first,update,audit):
    """Only consume the accepted prefix for this horizon. Positive bias means too fast."""
    k = first['before']
    n = update['n']
    fixes = audit['fixes'][:n]
    views = audit['views'][:n]
    if len(fixes)!=n or len(views)!=n or not 3<=k<=n-3:
        raise ValueError('invalid fixed split')
    t,p,v = (np.asarray(a,float) for a in zip(*fixes,strict=True))
    if not all(np.isfinite(a).all() for a in (t,p,v)) or np.any(np.diff(t)<=0):
        raise ValueError('unsupported timing or coordinates')
    op = integral(t)
    lengths = np.linalg.norm(v,axis=1)
    if lengths.min()<8. or lengths.max()>90.:
        raise ValueError('unsupported speeds')
    u = v/lengths[:,None]
    axis = v.mean(axis=0)
    if np.linalg.norm(axis)<1.:
        raise ValueError('inconsistent heading')
    axis /= np.linalg.norm(axis)
    projection = u@axis
    speed = v@axis
    if np.any(projection<.94):
        raise ValueError('unsupported turn')
    residual = (p-p[0])@axis-op@speed
    lag = np.abs(t[:,None]-t)
    cov = 9.*np.exp(-lag/1.90)+np.outer(speed,speed)*(.05**2+.09**2*np.exp(-lag/.52))
    cov += .5**2*(op@op.T)+.01*np.eye(n)
    design = np.column_stack((np.ones(n),(np.arange(n)>=k)*projection,-op@projection))
    precision = np.linalg.solve(cov,design)
    gram = precision.T@design
    rhs = precision.T@residual
    # Profile out the intercept and step. Fit slope with two prior strengths.
    base = np.linalg.solve(gram[:2,:2],np.column_stack((rhs[:2],gram[:2,2])))
    score = rhs[2]-gram[2,:2]@base[:,0]
    info = max(0.,gram[2,2]-gram[2,:2]@base[:,1])
    camera,weight = optical(t,p,v,u,k,op,views,np.asarray(audit['eye'],float))
    speed_bias = score/(info+1./2.**2)
    camera_bias = camera/(weight+1./2.**2)
    # Fused score is a sensitivity check. Both measurements reuse velocity,
    # so this is not an independent likelihood or an uncertainty estimate.
    fused = (score+camera)/(info+weight+1./2.**2)
    agree = fused if speed_bias*camera_bias>0. and abs(speed_bias-camera_bias)<1. else 0.
    def displacement(bias):
        return float(base[1,0]-base[1,1]*np.clip(bias,-3.,3.))
    values = dict(raw=update['estimate_m'],slope=displacement(speed_bias),
                  weak=displacement(score/(info+1.)),optical=displacement(camera_bias),
                  combined=displacement(fused),agree=displacement(agree or score/(info+1./.45**2)))
    return values,dict(velocity=float(speed_bias),optical=float(camera_bias),information=weight,
                       joint=float(fused),consensus=bool(agree))
