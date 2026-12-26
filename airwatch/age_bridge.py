"""Conditional velocity change tests for an apparent forward or backward step.

All inference is single-history. No proposed cause, pairing, absolute epoch,
trajectory identity or applied displacement is used as an input.
"""
import math

import numpy as np

from .age_profile import inputs

BASE = ('linear','predictive','local','bend','image')
LEARNED = ('velocity','joint','paired')
NAMES = BASE+LEARNED


def side(t,v):
    q = t-t.mean()
    ss = q@q
    if ss<=1.e-6:
        raise ValueError('insufficient time support')
    return t.mean(),v.mean(axis=0),q@v/ss,ss


def contrast(t,v,k,lag):
    """Predict the velocity difference between means from within-side slopes.

    The clock change affects the separation of the two sides, leaving each
    side's own time differences invariant under a constant epoch shift.
    """
    t0,v0,a0,s0 = side(t[:k],v[:k])
    t1,v1,a1,s1 = side(t[k:],v[k:])
    dt = t1-t0
    mean_var = 1./k+1./(len(t)-k)
    dv = v1-v0
    mean = (a0*s0+a1*s1)/(s0+s1)
    var = .55**2
    info = (s0+s1)/var+1./4.**2
    slope = (a0*s0+a1*s1)/(var*info)

    def cost(distance):
        # Profiled common acceleration with no regularization.
        r = dv-distance*mean
        linear = (r@r)/(var*(mean_var+distance**2/(s0+s1)))
        # Marginal predictive cost including its changing normalization.
        r = dv-distance*slope
        s = var*mean_var+distance**2/info
        predictive = (r@r)/s+3.*math.log(s)
        # Permit different endpoint accelerations. Propagate measurement
        # noise from both means and both fitted slopes to their midpoint.
        r = dv-distance*.5*(a0+a1)
        s = var*(mean_var+.25*distance**2*(1./s0+1./s1))
        bend = (r@r)/s+3.*math.log(s)
        return np.array([linear,predictive,bend])

    return cost(dt-lag)-cost(dt),float(np.linalg.norm(.5*(a0+a1))),float(np.linalg.norm(a0-a1))


def optical(first,update,audit,t,k,v,axis,lag):
    """Approximate the true travel coordinate by intersecting a line with the
    delivered image constraint. Lateral position and local heading are nuisance
    inputs, so this is camera-assisted, not independent of the trajectory.
    """
    eye = np.asarray(audit['eye'],float)
    fixes = audit['fixes']
    ref = fixes[k-1][0]
    u = v/np.linalg.norm(v,axis=1)[:,None]
    records = []
    for i,view in enumerate(audit['views'][:update['n']]):
        if view is None:
            continue
        stamp,direction,_ = view
        q = np.asarray(direction,float)
        projection = q@u[i]
        # In the development recordings the median transverse fraction
        # is only about 0.10 to 0.17. Limit noise amplification to 12.5x.
        if abs(projection)<.08:
            continue
        p = np.asarray(fixes[i][1],float)-eye
        # q is perpendicular to the current sight line at exposure time.
        # A translation along u cancels algebraically from this estimate.
        coordinate = (p-u[i]*((q@p)/projection))@axis
        records.append((stamp-ref,coordinate,abs(projection),int(i>=k)))
    if len(records)<6 or min(sum(r[3]==i for r in records) for i in (0,1))<2:
        return 0.,False
    exposure,x,w,_ = np.asarray(records).T
    scale = max(1.,float(np.ptp(exposure)))
    z = exposure/scale
    design = np.column_stack((np.ones(len(z)),z,z*z/2.,z**3/6.))
    ridge = np.diag([0.,0.,1./(4.*scale**2)**2,1./(.45*scale**3)**2])
    weighted = design.T*w**2
    beta = np.linalg.solve(weighted@design+ridge,weighted@(x-x.mean()))
    accel,jerk = beta[2]/scale**2,beta[3]/scale**3
    speed = v@axis
    # Remove a constant speed bias. Under recovery the pre-split samples
    # were old, so their hypothesized time shifts back, not the later ones.
    def cost(before,after):
        times = t-np.where(np.arange(len(t))<k,before,after)
        errors = speed-accel*times-.5*jerk*times**2
        errors -= errors.mean()
        return float(errors@errors)/.65**2
    return cost(max(-lag,0.),max(lag,0.))-cost(0.,0.),True


def observe(first,update,audit):
    t,k,v,axis,_,_,_,lag = inputs(first,update,audit)
    (linear,predictive,bend),strength,disagreement = contrast(t,v,k,lag)
    start = max(0,k-4)
    near = slice(start,k+4)
    local = contrast(t[near],v[near],k-start,lag)[0][1]
    image,supported = optical(first,update,audit,t,k,v,axis,lag)
    scores = np.array([linear,predictive,local,bend,image])
    if not np.isfinite(scores).all():
        raise ValueError('non-finite evidence')
    return dict(scores=scores,strong=strength>=1.5 and disagreement<=1.,
                supported=supported,signal=min(3.,strength*abs(lag)),
                disagreement=min(3.,disagreement))


def vector(x,with_image):
    end = len(BASE) if with_image else len(BASE)-1
    score = np.arcsinh(x['scores'][:end])
    return np.concatenate((score,score*x['signal'],score*x['disagreement']))


def predict(x,spec):
    if spec['version']!=1 or spec['base']!=list(BASE):
        raise ValueError('unexpected age bridge schema')
    scores = dict(zip(BASE,x['scores'].tolist(),strict=True))
    for method in LEARNED:
        model = spec['models'][method]
        z = np.clip(vector(x,method!='velocity')/model['scale'],-4.,4.)
        scores[method] = float(z@model['weights']+model['intercept'])
    return scores
