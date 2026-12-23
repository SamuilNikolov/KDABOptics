"""Compare the timing evidence left after allowing alternative forms of spatial drift."""
import math

import numpy as np

MODES = ('constant','world','camera','combined')


def whiten(times,basis,depth,columns,*,sigma,rho,random_deg,fixed_deg):
    """Innovation whitening for correlated 3D report error and two shared angle errors.

    Process a matrix of right hand sides through the same sequence of gains.
    The covariance state has five rows regardless of the observation duration.
    """
    z = np.zeros((5,columns.shape[1]))
    prior = np.diag([sigma**2]*3+[math.radians(fixed_deg)**2]*2)
    covariance = prior.copy()
    out = np.empty_like(columns,dtype=float)
    design = np.zeros((2,5))
    angular = math.radians(random_deg)**2
    for j,t in enumerate(times):
        if j:
            a = rho**((t-times[j-1])/.2)
            z[:3] *= a
            covariance[:3,:] *= a
            covariance[:,:3] *= a
            covariance[:3,:3] += (1.-a*a)*prior[:3,:3]
        design[:,:3] = basis[j]
        design[0,3] = design[1,4] = depth[j]
        cross = design@covariance
        s = cross@design.T
        s[0,0] += angular*depth[j]**2
        s[1,1] += angular*depth[j]**2
        # Solve the two triangular equations for both the innovations
        # and the state cross-covariance without forming a dense inverse.
        rows = slice(2*j,2*j+2)
        residual = columns[rows]-design@z
        w = np.linalg.cholesky(s)
        scaled = np.linalg.solve(w,np.column_stack((cross,residual)))
        gain = scaled[:,:5].T
        out[rows] = scaled[:,5:]
        z += gain@out[rows]
        covariance -= gain@gain.T
        covariance = (covariance+covariance.T)*.5
    return out


def fit(x,motion,y,bound):
    """Timing interval after profiling all columns of a spatial nuisance design."""
    u,s,_ = np.linalg.svd(x,full_matrices=False)
    rank = int(np.sum(s>s[0]*1.e-8))
    q = u[:,:rank]
    m = motion-q@(q.T@motion)
    z = y-q@(q.T@y)
    info = float(m@m)
    cross = float(z@m)
    center = cross/info if info>1.e-12 else 0.
    best = min(bound,max(-bound,center))
    residual = z-m*best
    cost = float(residual@residual)
    scale = max(1.,cost/(len(y)-rank-1))
    low,high = -bound,bound
    if info>1.e-12:
        radius = math.hypot(math.sqrt(9.*scale/info),center-best)
        low = min(best,max(low,center-radius))
        high = max(best,min(high,center+radius))
    return dict(status='estimated' if scale<=4. else 'inconsistent',rank=rank,
                scatter=scale,best_s=best,low_s=low,high_s=high,information=info)


def envelope(fits):
    """A sign requires agreement across every retained drift model."""
    if set(fits)!=set(MODES):
        raise ValueError('expected every motion model')
    accepted = [k for k,r in fits.items() if r['status']=='estimated']
    if not accepted:
        return dict(status='inconsistent',accepted=[])
    return dict(status='estimated',accepted=accepted,
                low_s=min(fits[k]['low_s'] for k in accepted),
                high_s=max(fits[k]['high_s'] for k in accepted))


def compare(times,rays,rates,points,*,bound=.25,sigma=3.,rho=.9,random_deg=.02,fixed_deg=.015):
    """First-order timing sensitivity on a static, previously linked camera."""
    t,r,v,p = (np.asarray(x,float) for x in (times,rays,rates,points))
    if (t.ndim!=1 or len(t)>4096 or any(x.shape!=(len(t),3) for x in (r,v,p))
            or not all(np.isfinite(x).all() for x in (t,r,v,p)) or np.any(np.diff(t)<=0.)
            or np.any(np.abs(np.linalg.norm(r,axis=1)-1.)>1.e-6)):
        raise ValueError('invalid time or bearing measurements')
    if (not all(math.isfinite(x) for x in (bound,sigma,rho,random_deg,fixed_deg))
            or not 0<bound<=1 or not 0<sigma or not 0<=rho<1 or min(random_deg,fixed_deg)<0):
        raise ValueError('invalid uncertainty assumptions')
    if len(t)<12 or t[-1]-t[0]<3.:
        return dict(status='warmup')
    right = np.cross(r,[0.,0.,1.])
    length = np.linalg.norm(right,axis=1)
    depth = np.sum(r*p,axis=1)
    if np.any(length<1.e-6) or np.any(depth<=0):
        return dict(status='outside_geometry')
    right /= length[:,None]
    b = np.stack((right,np.cross(right,r)),axis=1)
    design = b.reshape(-1,3)
    y = np.einsum('ijk,ik->ij',b,p).ravel()
    motion = np.einsum('ijk,ik->ij',b,depth[:,None]*v).ravel()
    # Offsets and slopes in the local transverse plane are separate from
    # a world-fixed velocity error. Epoch centering keeps coefficients stable.
    u = np.repeat((t-t[0])/(t[-1]-t[0])-.5,2)[:,None]
    camera = np.tile(np.eye(2),(len(t),1))
    columns = np.column_stack((design,design*u,camera,camera*u,motion,y))
    raw = whiten(t,b,depth,columns,sigma=sigma,rho=rho,random_deg=random_deg,fixed_deg=fixed_deg)
    models = (raw[:,:3],raw[:,:6],raw[:,[0,1,2,6,7,8,9]],raw[:,:10])
    fits = {k:fit(x,raw[:,-2],raw[:,-1],bound) for k,x in zip(MODES,models,strict=True)}
    return dict(envelope(fits),models=fits,samples=len(t),duration_s=float(t[-1]-t[0]),bound_s=bound)
