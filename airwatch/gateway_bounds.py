"""Bound a target change without assuming that it shares a peer timing event."""
from dataclasses import dataclass
from math import hypot,isfinite,sqrt
from statistics import median

from .gateway_fit import Sample,contrasts

POLICIES = {'independent':(0.,),'shared':(1.,),'unknown':(0.,1.)}


@dataclass(frozen=True)
class Observation:
    sample: Sample
    link: tuple | None
    offset_m: float | None
    across_mps: float | None


@dataclass(frozen=True)
class Interval:
    low: float
    high: float
    estimate: float
    direction: int
    image_agrees: bool
    comparisons: int
    latest_snapshot: float
    evidence: tuple


def image_delta(rows,split):
    """Use the target's signed optical residual change on the same association."""
    before = [r for r in rows if r.sample.snapshot<=split.left][-3:]
    after = [r for r in rows if r.sample.snapshot>=split.right][:3]
    samples = before+after
    if len(before)<2 or len(after)<2 or not samples[0].link:
        return None
    if any(r.link!=samples[0].link or r.offset_m is None or r.across_mps is None for r in samples):
        return None
    delta = median(r.offset_m for r in after)-median(r.offset_m for r in before)
    rate = median(r.across_mps for r in after)
    return delta,rate,tuple(r.sample.snapshot for r in samples)


def bounds(rows,event,now,policy='unknown',scale=2.58):
    """Union over all supported report splits and endpoint clock fractions.

    For a fixed split, the centre is affine in the clock fraction and
    the noise penalty is a Euclidean norm. Thus the minimum lower bound
    and maximum upper bound over [0,1] occur at endpoints.
    """
    if policy not in POLICIES or not isfinite(scale) or scale<=0 or not isfinite(now):
        raise ValueError('invalid policy, scale or time')
    if not event or event.kind!='time' or event.available>now:
        return None
    delivered = [r for r in rows if r.sample.available<=now]
    if not delivered or now-delivered[-1].sample.snapshot>2.75:
        return None
    terms = contrasts([r.sample for r in delivered])
    eligible = [r for r in terms if r.left<event.through and event.after<r.right]
    if not eligible or eligible[0].left>event.after or eligible[-1].right<event.through:
        return None
    lows,highs,centres,offsets,used = [],[],[],[],set()
    for r in eligible:
        image = image_delta(delivered,r)
        for fraction in POLICIES[policy]:
            lag = fraction*event.lag_s
            centre = -r.rhs/r.precision+r.rate*lag
            sd = hypot(1./sqrt(r.precision),r.rate*fraction*event.lag_sigma_s)
            lows.append(centre-scale*sd)
            highs.append(centre+scale*sd)
            centres.append(centre)
            if image:
                offsets.append(image[0]+lag*image[1])
                used.update(image[2])
    lo,hi = min(lows),max(highs)
    sign = 1 if lo>0 else -1 if hi<0 else 0
    corroborated = bool(sign and len(offsets)==len(centres) and min(sign*y for y in offsets)>2.)
    estimate = .5*(min(centres)+max(centres))
    return Interval(lo,hi,estimate,sign,corroborated,len(centres),
                    delivered[-1].sample.snapshot,tuple(sorted(used)))
