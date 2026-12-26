"""Experimental timing warnings for a known nominal 2 Hz receipt stream.

Use only at the first optical response. Time zero is the first report epoch
after the estimated split. No emitter sequence, clock truth or identity input.
"""
from math import cos,exp,hypot,isfinite,log,pi,sin,sqrt
from statistics import fmean,median

NAMES = ('gap','phase','surprise','aligned')
PERIOD = .5


def concentration(times):
    a = [2.*pi*t/PERIOD for t in times]
    return fmean(map(cos,a)),fmean(map(sin,a))


def mixture(dt,sigma,loss,extra=0.):
    # Sum over missing emissions. For a delay decrease two packets may
    # exchange order. This simple local model handles only positive gaps.
    score = 0.
    for k in range(1,13):
        sd = hypot(sigma*sqrt(k),extra)
        score += (1.-loss)*loss**(k-1)*exp(-.5*((dt-k*PERIOD)/sd)**2)/sd
    return max(1e-15,score)


def evidence(receipts,gap,value,speed,sd):
    t = tuple(receipts)
    if (not all(isfinite(a) for a in (*t,gap,value,speed,sd)) or
            gap<=0. or speed<=0. or sd<=0. or len(t)>128):
        raise ValueError('invalid timing or response')
    dt = [b-a for a,b in zip(t,t[1:])]
    if any(a<0. for a in dt):
        raise ValueError('unordered receipts')
    # Consider gaps with an endpoint inside the uncertain transition
    # and gaps spanning the split. Leave at least three stamps on each side.
    cuts = [i for i in range(3,len(t)-2) if t[i]>=-gap-.06 and t[i-1]<=.06]
    if not cuts:
        return None
    outside = [a for i,a in enumerate(dt,1) if i not in cuts]
    deviations = [abs(a-round(a/PERIOD)*PERIOD) for a in outside]
    sigma = min(.12,max(.045,1.48*median(deviations)))
    expected = sum(max(1,round(a/PERIOD)) for a in outside)
    loss = (1.5+expected-len(outside))/(9.+expected)
    # Estimate the delay change needed to explain this apparent step.
    needed = -value/speed
    uncertainty = hypot(sd/speed,.05)
    scores = []
    for i in cuts:
        x,y = concentration(t[max(0,i-4):i])
        a,b = concentration(t[i:i+4])
        phase = hypot(a-x,b-y)
        d = dt[i-1]
        null = log(mixture(d,sigma,loss))
        alternative = log(mixture(d-needed,sigma,loss,uncertainty))
        scores.append((abs(d-PERIOD),phase,-null,alternative-null))
    return dict(zip(NAMES,map(max,zip(*scores)),strict=True))


def warnings(scores,limits):
    return {m:scores is not None and scores[m]>limits[m] for m in NAMES}
