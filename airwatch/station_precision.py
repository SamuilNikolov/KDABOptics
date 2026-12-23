"""Station-level paired precision for an explicitly stratified analytical design.

These quantities condition on the chosen paths or trajectory generator.
Do not treat packets, repeated profile settings, or render variants as
independent stations. No input here affects the detector.
"""
from collections import defaultdict
import math


def binary(rows,alpha=.05):
    """Each row gives stratum, station, candidate, reference, both outcomes Boolean.

    Weight strata by their actual allocated station count. Retain exact
    gains and losses. Attach a distribution-free pointwise interval for
    each arm and the difference under independent station draws. The
    within-stratum SE is descriptive, never a substitute for the interval.
    """
    if not 0.<alpha<1.:
        raise ValueError('invalid tail probability')
    groups = defaultdict(list)
    seen = set()
    for stratum,station,trial,baseline in rows:
        if station in seen:
            raise ValueError('one paired result per station required')
        if type(trial) is not bool or type(baseline) is not bool:
            raise ValueError('missing or non-Boolean result')
        seen.add(station)
        groups[stratum].append((int(trial),int(baseline)))
    if not groups:
        raise ValueError('empty comparison')
    n = len(seen)
    def column(fn,width,lower,upper):
        total = 0
        variation = 0.
        for group in groups.values():
            values = [fn(*v) for v in group]
            size = len(values)
            subtotal = sum(values)
            total += subtotal
            if size>1:
                # n_h times the unbiased within-stratum variance.
                variation += (size*sum(v*v for v in values)-subtotal**2)/(size-1)
        scale = total/n
        radius = width*math.sqrt(math.log(2./alpha)/(2.*n))
        low,high = max(lower,scale-radius),min(upper,scale+radius)
        # At an endpoint the chance that independent Bernoulli observations
        # all agree is at most their mean success probability raised to n.
        # Use this only as a separate one-sided bound for a binary arm.
        extreme = None
        if width==1 and total in (0,n):
            extreme = -math.expm1(math.log(alpha)/n)
        return dict(count=total,estimate=scale,low=low,high=high,
                    se=math.sqrt(variation)/n if all(len(g)>1 for g in groups.values()) else None,
                    unseen_upper=extreme)
    return dict(stations=n,strata=len(groups),alpha=alpha,
                gained=sum(a>b for g in groups.values() for a,b in g),
                lost=sum(a<b for g in groups.values() for a,b in g),
                candidate=column(lambda a,b:a,1,0.,1.),
                reference=column(lambda a,b:b,1,0.,1.),
                difference=column(lambda a,b:a-b,2,-1.,1.))
