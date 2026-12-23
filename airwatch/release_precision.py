"""Simultaneous bounded-error comparisons on independent analytical stations."""
from math import isfinite,log,log1p

# Profile, reporting delay (ms), spatial axis, size (m), outcome.
PRIMARY = (
    ('nominal',0,'lateral',25,'accurate'),
    ('quick',0,'lateral',25,'accurate'),
    ('switch',0,'vertical',25,'accurate'),
    ('combined',200,'sloped',25,'accurate'),
    ('reset_switch',0,'lateral',25,'accurate'),
    ('reset6',0,'radial',150,'raw'),
)
# Two station families, four Bernoulli counts per contrast, two tails.
TAIL = .05/(2*len(PRIMARY)*4*2)


def interval(count,n,tail=TAIL):
    """Invert Bernoulli Chernoff tails for an average of independent, unequal risks."""
    if type(n)!=int or type(count)!=int or n<1 or not 0<=count<=n or not 0.<tail<.5:
        raise ValueError('invalid count or tail probability')
    f = count/n
    critical = -log(tail)/n

    def boundary(extreme):
        if f==extreme:
            return f
        inner,outer = f,extreme
        for _ in range(64):
            p = (inner+outer)*.5
            if p in (inner,outer):
                break
            loss = f*(log(f)-log(p)) if f else 0.
            if f<1.:
                loss += (1.-f)*(log1p(-f)-log1p(-p))
            if loss<critical:
                inner = p
            else:
                outer = p
        return outer

    return boundary(0.),boundary(1.)


def paired(n,candidate,reference,gained,lost):
    """Pair by station. Shared controls, delays and scenarios do not increase n."""
    x = dict(candidate=candidate,reference=reference,gained=gained,lost=lost)
    out = dict(stations=n,tail=TAIL,**x)
    for k,v in x.items():
        out[k+'_low'],out[k+'_high'] = interval(v,n)
    if (candidate-gained!=reference-lost or candidate<gained or reference+gained>n):
        raise ValueError('impossible matched table')
    out['delta'] = (candidate-reference)/n
    out['low'] = max(out['gained_low']-out['lost_high'],out['candidate_low']-out['reference_high'])
    out['high'] = min(out['gained_high']-out['lost_low'],out['candidate_high']-out['reference_low'])
    if not isfinite(out['delta']) or not out['low']<=out['delta']<=out['high']:
        raise ValueError('internal bound inconsistency')
    return out


def contrasts(rows,method):
    index = {}
    for row in rows:
        key = (row['family'],row['profile'],int(row['delay_ms']),row['axis'],int(row['size']),row['method'])
        if key in index:
            raise ValueError('duplicate station summary')
        index[key] = row
    for family in ('circuit','maneuver'):
        for p,h,axis,size,metric in PRIMARY:
            k = (family,p,h,axis,size)
            a,b = index[(*k,method)],index[(*k,'angle60')]
            n = int(a['stations'])
            if n!=int(b['stations']):
                raise ValueError('different station counts')
            result = paired(n,int(a[metric]),int(b[metric]),
                            int(a[metric+'_base_gained']),int(a[metric+'_base_lost']))
            yield dict(family=family,profile=p,delay_ms=h,axis=axis,size=size,
                       metric=metric,method=method,**result)
