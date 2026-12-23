"""Profile an individual ENU component over a bounded timing nuisance."""
import math

import numpy as np


def edges(intercept,slope,sd,low,high,best,gradient,information,budget):
    """Exact support for a linear center and concave quadratic variance.

    Around the constrained optimum the clock cost rises by
    gradient*d + information*d^2. Each sign has one concave objective.
    Bisection on the derivative also handles a nearly flat profile.
    """
    values = (intercept,slope,sd,low,high,best,gradient,information,budget)
    if (not all(map(math.isfinite,values)) or not low<=best<=high
            or information<0 or sd<0 or budget<=0):
        raise ValueError('invalid profile')
    def remaining(d):
        return budget-d*(gradient+information*d)
    if min(remaining(low-best),remaining(high-best))<-1.e-6*budget:
        raise ValueError('timing interval exceeds allowed profile cost')
    def upper(sign):
        a,b = low-best,high-best
        def value(d):
            return sign*(intercept+slope*d)+sd*math.sqrt(max(0.,remaining(d)))
        for _ in range(48):
            m = (a+b)/2.
            derivative = (2.*sign*slope*math.sqrt(max(0.,remaining(m)))
                          -sd*(gradient+2.*information*m))
            if derivative>0.:
                a = m
            else:
                b = m
        return max(value(low-best),value(high-best),value((a+b)/2.))
    return -upper(-1.),upper(1.)


def intervals(design,motion,y,*,bound=.25,multiplier=3.,nuisance=None):
    """Solve a whitened translation and time model, profiling all other coordinates.

    The support of an individual component can remain bounded even when the
    full translation has a null direction. Never use a minimum-norm solution
    as a point estimate on a component with a nonzero null projection.
    """
    a,m,z = (np.asarray(x,float) for x in (design,motion,y))
    if (z.ndim!=1 or len(z)<6 or a.shape!=(len(z),3) or m.shape!=z.shape
            or not all(np.isfinite(x).all() for x in (a,m,z))
            or not 0<=bound<=1 or not 0<multiplier<math.inf):
        raise ValueError('invalid axis fit')
    removed = 0
    ref = 0.
    if nuisance is not None:
        x = np.asarray(nuisance,float)
        if (x.ndim!=2 or x.shape[0]!=len(z) or not 1<=x.shape[1]<len(z)-4
                or not np.isfinite(x).all()):
            raise ValueError('invalid nuisance design')
        q,d,_ = np.linalg.svd(x,full_matrices=False)
        removed = int(np.sum(d>d[0]*1.e-8))
        q = q[:,:removed]
        ref = float(np.linalg.norm(a,ord=2))
        a,m,z = [v-q@(q.T@v) for v in (a,m,z)]
    u,s,vt = np.linalg.svd(a,full_matrices=False)
    rank = int(np.sum(s>max(ref,s[0])*1.e-8))
    q = u[:,:rank]
    mapping = (vt[:rank].T/s[:rank])@q.T
    null = np.linalg.norm(vt[rank:],axis=0)
    residual = z-q@(q.T@z)
    remaining = m-q@(q.T@m)
    info = float(remaining@remaining)
    cross = float(residual@remaining)
    best = float(np.clip(cross/info,-bound,bound)) if info>1.e-12 else 0.
    error = residual-remaining*best
    cost = float(error@error)
    scale = max(1.,cost/(len(z)-removed-rank-1))
    result = dict(rank=rank,nuisance_rank=removed,scatter=scale,best_s=best,loss=cost,axes={})
    if scale>4.:
        return dict(result,status='inconsistent')
    budget = multiplier**2*scale
    # Use the quadratic at its constrained minimum. Compute the positive
    # distance to either limit without subtracting large near-equal terms.
    gradient = 2.*(info*best-cross)
    def reach(direction,limit):
        b = direction*gradient
        denominator = math.hypot(b,2*math.sqrt(info*budget))+b
        return limit if denominator<=0 else min(limit,2.*budget/denominator)
    low = best-reach(-1,bound+best)
    high = best+reach(1,bound-best)
    result.update(status='estimated',low_s=low,high_s=high)
    coeff = mapping@(z-best*m)
    sensitivity = -mapping@m
    for i,axis in enumerate(('east','north','up')):
        if null[i]>1.e-10:
            result['axes'][axis] = dict(status='unbounded')
            continue
        sd = float(np.linalg.norm(mapping[i]))
        center = float(coeff[i])
        slope = float(sensitivity[i])
        lo,hi = edges(center,slope,sd,low,high,best,gradient,info,budget)
        result['axes'][axis] = dict(status='bounded',estimate_m=center,low_m=lo,high_m=hi,
                                    fixed_scale_m=sd*math.sqrt(scale),slope_mps=slope,
                                    sign=1 if lo>0. else -1 if hi<0. else 0)
    return result


MODELS = ('constant','horizontal','linear','lateral')


def compare(times,rays,rates,points,*,sigma=3.,rho=.9,random_deg=.02,fixed_deg=.015,
            bound=.25,multiplier=3.,models=MODELS):
    """Build the same observation model as Clock845 without its full-vector gate.

    Coordinate intervals are model sensitivity diagnostics. They are not
    independent or simultaneously calibrated, even with matching covariance.
    """
    if not models or len(set(models))!=len(models) or set(models)-set(MODELS):
        raise ValueError('invalid displacement models')
    t,r,v,p = (np.asarray(x,float) for x in (times,rays,rates,points))
    if (t.ndim!=1 or any(x.shape!=(len(t),3) for x in (r,v,p))
            or not all(np.isfinite(x).all() for x in (t,r,v,p))
            or np.any(np.diff(t)<=0) or not np.allclose(np.linalg.norm(r,axis=1),1.,atol=1.e-6,rtol=0)):
        raise ValueError('invalid axis observations')
    if (not all(math.isfinite(x) for x in (sigma,rho,random_deg,fixed_deg))
            or sigma<=0 or not 0<=rho<1 or min(random_deg,fixed_deg)<0
            or not 0<=bound<=1 or not 0<multiplier<math.inf):
        raise ValueError('invalid axis model')
    if len(t)<12 or t[-1]-t[0]<3.:
        return {k:dict(status='warmup',axes={}) for k in models}
    right = np.cross(r,[0.,0.,1.])
    norm = np.linalg.norm(right,axis=1)
    depth = np.sum(r*p,axis=1)
    if np.any(norm<1.e-6) or np.any(depth<=0):
        return {k:dict(status='outside_geometry',axes={}) for k in models}
    right /= norm[:,None]
    basis = np.stack((right,np.cross(right,r)),axis=1)
    a = basis.reshape(-1,3)
    y = np.einsum('ijk,ik->ij',basis,p).ravel()
    motion = np.einsum('ijk,ik->ij',basis,depth[:,None]*v).ravel()
    # Repeated times give two tangent rows per packet. A flat ordering
    # avoids a four-dimensional covariance tensor.
    repeated = np.repeat(t,2)
    covariance = sigma**2*rho**(np.abs(repeated[:,None]-repeated[None,:])/.2)*(a@a.T)
    bias = np.outer(depth,depth)*math.radians(fixed_deg)**2
    covariance[::2,::2] += bias
    covariance[1::2,1::2] += bias
    covariance.flat[::len(a)+1] += np.repeat((depth*math.radians(random_deg))**2,2)
    # Estimate translation at the temporal midpoint. Profile out a possible
    # drift in EN, ENU, or across the changing azimuth of the visual track.
    relative = repeated-(t[0]+t[-1])/2
    lateral = np.where(np.arange(len(a))%2==0,relative,0.)
    system = np.linalg.solve(np.linalg.cholesky(covariance),
                             np.column_stack((a,motion,y,a*relative[:,None],lateral)))
    extra = dict(constant=None,horizontal=system[:,5:7],linear=system[:,5:8],lateral=system[:,8:])
    return {k:intervals(system[:,:3],system[:,3],system[:,4],bound=bound,
                        multiplier=multiplier,nuisance=extra[k]) for k in models}


def profile(times,rays,rates,points,**kwargs):
    return compare(times,rays,rates,points,models=('constant',),**kwargs)['constant']
