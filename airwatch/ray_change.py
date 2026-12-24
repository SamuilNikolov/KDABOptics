"""Require the signed change to improve the fit to the actual camera rays."""
from math import sqrt
from statistics import median

from .epoch_bias import BiasMonitor,contrast
from .epoch_shift import abrupt
from .sparse_motion import dot,unit

LEVELS = (4.4,3.4,2.8)
GATES = ('motion','level','gain','difference','fusion')


def leverage(fix,eye):
    """Fraction of a metre of forward travel visible in the image plane."""
    ray = unit(tuple(x-y for x,y in zip(fix.point,eye,strict=True)))
    axis = unit(fix.speed)
    if ray is None or axis is None:
        return 0.
    return sqrt(max(0.,1.-dot(axis,ray)**2))


def check(buffer,boundary,estimate):
    """Evaluate two competing optical predictions on the same linked frames.

    Compare absolute projected error before and after removing the proposed
    spatial step. Estimate a local camera bias from the pre-change rays too.
    No shift label, simulated onset, control arm or aircraft name is used.
    """
    history = list(buffer)
    link = history[-1][1]
    if link is None or any(k!=link or v is None for _,k,v in history[boundary-2:]):
        return {}
    eye = link[0][2]
    before = [v for _,k,v in history[:boundary] if k==link and v is not None]
    offset = median(before)
    samples = [(leverage(f,eye),v) for f,_,v in history[boundary:]]
    if len(samples)<3 or median(x for x,y in samples)<.15:
        return {}

    def gain(bias):
        return median(abs(y-bias)-abs(y-bias-x*estimate) for x,y in samples)

    plain,delta = gain(0.),gain(offset)
    # Weighted median of the projected distance after baseline removal.
    # Limit leverage of an almost radial view and of outlying image errors.
    weights = sorted(((y-offset)/x,x*x) for x,y in samples if x>=.15)
    remaining = .5*sum(w for _,w in weights)
    for value,w in weights:
        remaining -= w
        if remaining<=0.:
            break
    return dict(ray_gain_m=plain,change_gain_m=delta,optical_m=value,
                baseline_m=offset,post_count=len(samples))


class RayChange(BiasMonitor):
    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row.update(evidence={},candidates={})
        m = row['change']
        if not m or not abrupt(m,min(LEVELS)):
            return row
        if not row['abrupt_step']:
            m.update(contrast([v[0] for v in self.buffer],m,self.noise))
        size = m['estimate_m']
        if m['advantage']<=4. or m['uncorrelated_step_m']*size<=0.:
            return row
        tests = {'motion':size}
        if (m['image_component_m'] or 0.)>2.:
            tests['level'] = size
        evidence = check(self.buffer,m['before'],size)
        row['evidence'] = evidence
        if evidence and evidence['ray_gain_m']>1.:
            tests['gain'] = size
            if evidence['change_gain_m']>1.:
                tests['difference'] = size
                # A bounded correction. Report and image errors share the
                # reported point and clock, so no independent variance claim.
                adjustment = max(-8.,min(8.,evidence['optical_m']-size))
                tests['fusion'] = size+.25*adjustment
        for z in LEVELS:
            if abrupt(m,z):
                row['candidates'][str(z)] = tests
        return row
