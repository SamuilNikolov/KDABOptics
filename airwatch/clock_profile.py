"""Profile a bounded common time shift against a constant position error.

The input for each timestamp is a measured optical bearing, its estimated
unit-vector derivative and a reported ENU point, relative to a fixed eye.
Positive dt means that the reported state is ahead of the optical exposure.
All output scales are model diagnostics, not calibrated confidence bounds.
"""
import math

import numpy as np


def profile(times,rays,rates,points,*,bound=.25,sigma=3.,rho=.9,random_deg=.02,fixed_deg=.015):
    """First-order tangent model y = B bias + range B ray_rate dt + noise.

    Evaluate timing alone and after removing the span of all constant ENU
    translations. If a straight path can absorb a time shift, its timing
    interval should span the entire search domain even with excellent data.
    """
    t,r,v,p = (np.asarray(x,float) for x in (times,rays,rates,points))
    if (t.ndim!=1 or any(x.shape!=(len(t),3) for x in (r,v,p))
            or not all(np.isfinite(x).all() for x in (t,r,v,p))
            or np.any(np.diff(t)<=0) or not np.allclose(np.linalg.norm(r,axis=1),1.,atol=1.e-6,rtol=0)):
        raise ValueError('invalid or unordered optical samples')
    if (not all(math.isfinite(x) for x in (bound,sigma,rho,random_deg,fixed_deg))
            or not 0<=bound<=1 or sigma<=0 or not 0<=rho<1 or min(random_deg,fixed_deg)<0):
        raise ValueError('invalid timing budget or uncertainty')
    if len(t)<12 or t[-1]-t[0]<3.:
        return dict(status='warmup')
    right = np.cross(r,[0.,0.,1.])
    norm = np.linalg.norm(right,axis=1)
    depth = np.sum(r*p,axis=1)
    if np.any(norm<1.e-6) or np.any(depth<=0):
        return dict(status='outside_geometry')
    right /= norm[:,None]
    basis = np.stack((right,np.cross(right,r)),axis=1)
    design = basis.reshape(-1,3)
    y = np.einsum('ijk,ik->ij',basis,p).ravel()
    motion = np.einsum('ijk,ik->ij',basis,v*depth[:,None]).ravel()
    dt = np.abs(t[:,None]-t[None,:])
    noise = np.kron(sigma**2*rho**(dt/.2),np.ones((2,2)))*(design@design.T)
    # The angular alignment contribution is one shared draw per axis.
    shared = np.kron((depth*math.radians(fixed_deg))[:,None],np.eye(2))
    noise += shared@shared.T
    noise.flat[::len(noise)+1] += np.repeat((depth*math.radians(random_deg))**2,2)
    whitened = np.linalg.solve(np.linalg.cholesky(noise),np.column_stack((design,motion,y)))
    a,m,z = whitened[:,:3],whitened[:,3],whitened[:,4]
    u,s,vt = np.linalg.svd(a,full_matrices=False)
    rank = int(np.sum(s>s[0]*1.e-8))
    q = u[:,:rank]
    residual = z-q@(q.T@z)
    remaining = m-q@(q.T@m)

    def fit(obs,column):
        info = float(column@column)
        shift = float(np.clip(obs@column/info,-bound,bound)) if info>1.e-12 else 0.
        error = obs-column*shift
        return shift,float(error@error)

    raw,clock_cost = fit(z,m)
    best,cost = fit(residual,remaining)
    scale = max(1.,cost/(len(z)-rank-1))
    # Invert the profiled cost on the specified domain. On a boundary
    # optimum this is asymmetric. A flat profile admits the full domain.
    info = float(remaining@remaining)
    low,high = -bound,bound
    if info>1.e-12:
        center = float(residual@remaining/info)
        radius = math.hypot(math.sqrt(9.*scale/info),best-center)
        low,high = max(low,center-radius),min(high,center+radius)
    result = dict(status='inconsistent' if scale>4. else 'partial',samples=len(t),rank=rank,
                  scatter=scale,clock_only_s=raw,profile_s=best,interval_s=[low,high],
                  shift_excludes_zero=low>0. or high<0.,zero_cost=float(z@z),
                  clock_cost=clock_cost,position_cost=float(residual@residual),joint_cost=cost,
                  position_score=math.sqrt(max(0.,clock_cost-cost)/scale),
                  clock_score=math.sqrt(max(0.,float(residual@residual)-cost)/scale))
    if rank==3:
        mapping = (vt.T/s)@u.T
        offset = mapping@(z-best*m)
        # Include the maximum ENU excursion over plausible timing values
        # separately from the worst-axis noise at fixed timing.
        excursion = float(np.linalg.norm(mapping@m))*max(best-low,high-best)
        worst = math.sqrt(scale)/float(s[-1])
        result.update(fixed_clock_sigma_m=worst,timing_excursion_m=excursion)
        if worst<=50. and excursion<=10. and scale<=4.:
            result.update(status='conditional',enu_m=offset.tolist())
    return result
