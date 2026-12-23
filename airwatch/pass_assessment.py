"""Evaluate the first available indication on paired analytical stations.

The decision function only consumes Observations. All reference inputs
enter after the complete arrays of estimates and thresholds are available.
"""
import numpy as np

from .dose_grid import norm,rolling
from .joint_change import run,SPLIT
from .pass_interventions import CASES

FIXED_S,FOLLOW_S = 5.,2.2
LATE = 9.


def decide(observations):
    return run(observations.stamps,observations.rays,observations.reports)


def pack(values,present=None):
    """Use null for an unavailable measurement, retaining signed components."""
    x = np.round(values,7)
    if not np.isfinite(x).all():
        raise ValueError('non-finite measurement')
    if present is None:
        return x.tolist()
    return [v if ok else None for v,ok in zip(x.tolist(),present,strict=True)]


def evaluate(scene,delta,observed,votes,methods):
    t = scene.t
    onset = int(np.searchsorted(t,0.))
    fixed = int(np.searchsorted(t,FIXED_S))
    if (len(t)!=125 or onset!=80 or fixed!=105 or len(delta)!=len(CASES)
            or not observed['valid'][onset:].all() or scene.exposure[-1]>=LATE):
        raise ValueError('unexpected station support')
    basis = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    target = np.einsum('ijk,qik->qij',basis,delta)
    mean_target = rolling(target,observed['start'])
    center = observed['center']
    error = center-target
    smooth_error = norm(center-mean_target)
    cols = np.arange(len(delta))
    aligned = (norm(mean_target)>=.1)&(np.sum(center*mean_target,axis=-1)>0.)
    result = {}
    for m in methods:
        active = votes[m]
        if np.any(active[:,:onset]!=active[:1,:onset]):
            raise ValueError('intervention changed earlier decisions')
        hit = active[:,onset:].any(axis=1)
        first = onset+np.argmax(active[:,onset:],axis=1)
        j = cols,first
        timestamp = scene.exposure[first]
        later = np.searchsorted(t,t[first]+FOLLOW_S)
        supported = hit & (later<len(t))
        later = np.minimum(later,len(t)-1)
        origin = observed['origin'][m][j]
        has_fit = hit & (origin>=0)
        fit_index = cols,np.maximum(0,origin-SPLIT)
        visual = observed['changes']['optical'][fit_index]
        report = observed['changes']['enu'][fit_index]
        # The fit, when present, estimates a change rather than an absolute
        # level. Never pick between current mean and jump according to truth.
        estimate = np.where(has_fit[:,None],visual,center[j])
        chosen_error = estimate-target[j]
        direction = (norm(target[j])>=.1)&(np.sum(estimate*target[j],axis=1)>0.)
        result[m] = dict(early=bool(active[0,:onset].any()),time=pack(timestamp,hit),
            rolling_aligned=(hit&aligned[j]).tolist(),aligned=(hit&direction).tolist(),
            first_error=pack(norm(error[j]),hit),rolling_error=pack(smooth_error[j],hit),
            estimate_error=pack(norm(chosen_error),hit),
            target=pack(norm(target[j]),hit),estimate=pack(norm(estimate),hit),
            onset_delta=pack(t[origin]-t[onset],has_fit),
            enu_error=pack(norm(report-delta[:,onset]),has_fit),
            altitude_jump_error=pack(report[:,2]-delta[:,onset,2],has_fit),
            change_error=pack(norm(visual-target[:,onset]),has_fit),
            follow_time=pack(scene.exposure[later],supported),
            follow_error=pack(norm(error[cols,later]),supported))
    return dict(fixed_time=round(float(scene.exposure[fixed]),7),
                fixed_error=pack(norm(error[:,fixed])),fixed_target=pack(norm(target[:,fixed])),
                right_error=pack(error[:,fixed,0]),up_error=pack(error[:,fixed,1]),
                methods=result)


def metrics(row):
    """Derive paired outcomes once, on the precision preserved in each receipt."""
    n = len(CASES)
    def get(k):
        return np.array(row[k],float)
    delay = get('time')
    hit = np.isfinite(delay)
    quiet = not row['early'] and not hit[0]
    signal = np.array([k not in ('control','radial') for k,_ in CASES])
    paired = hit & quiet & signal
    aligned = paired & np.array(row['aligned'])
    accurate = aligned & (get('estimate_error')<=5.)
    fit = np.isfinite(get('onset_delta'))
    step = np.array([k!='ramp' for k,_ in CASES])
    measured = aligned & fit & step
    details = dict(raw=hit,paired=paired,signed=aligned,
                   rolling_signed=paired & np.array(row['rolling_aligned']),
                   prompt=aligned & (delay<=2.),accurate=accurate,
                   prompt_accurate=accurate & (delay<=2.),
                   fit=measured,exact=measured & (get('onset_delta')==0.),
                   enu5=measured & (get('enu_error')<=5.),
                   followed=aligned & np.isfinite(get('follow_time')),
                   follow5=aligned & (get('follow_error')<=5.))
    return dict(quiet=np.full(n,quiet),early=np.full(n,row['early']),**details)
