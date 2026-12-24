"""Separate a physical shift boundary from the peer clock-change boundary."""
from dataclasses import dataclass
from math import isfinite,sqrt
from statistics import mean

from .gateway_fit import Contrast,contrasts
from .gateway_bounds import Interval


@dataclass(frozen=True)
class Pair:
    clock: Contrast
    shift: Contrast
    quadratic: float
    linear: float
    constant: float
    slope: float
    intercept: float

    def cost(self,lag):
        return self.quadratic*lag**2-2*self.linear*lag+self.constant

    def centre(self,lag):
        return self.slope*lag+self.intercept

    def vertex(self,lo,hi):
        return max(lo,min(hi,self.linear/self.quadratic)) if self.quadratic>0 else lo

    def feasible(self,lo,hi,ceiling):
        """Time range and a conservative displacement envelope on this split pair."""
        best = self.cost(self.vertex(lo,hi))
        if best>ceiling:
            return None
        if self.quadratic>0:
            centre = self.linear/self.quadratic
            width = sqrt(max(0.,(ceiling-self.cost(centre))/self.quadratic))
            lo,hi = max(lo,centre-width),min(hi,centre+width)
        d0,d1 = self.centre(lo),self.centre(hi)
        noise = sqrt(max(0.,ceiling-best)/self.shift.precision)
        return lo,hi,min(d0,d1)-noise,max(d0,d1)+noise


def pair(clock,shift,cross):
    # Residual shortfall = speed * lag at k minus displacement at j.
    # Condition on lag and eliminate the single displacement coefficient.
    v = clock.rate
    b = cross[clock.left,shift.left]*v
    e = shift.precision
    a = clock.precision*v*v-b*b/e
    l = v*clock.rhs-shift.rhs*b/e
    if clock.left==shift.left:
        # Identical columns leave every lag observationally interchangeable.
        a,l = 0.,0.
    elif a<=0.:
        raise ValueError('degenerate change columns')
    return Pair(clock,shift,a,l,-shift.rhs**2/e,b/e,-shift.rhs/e)


def support(rows,model,lo,hi,sign):
    """Require a signed optical change for all lags in the feasible interval."""
    left,right = model.shift.left,model.shift.right
    before = [r for r in rows if r.sample.snapshot<=left][-3:]
    after = [r for r in rows if r.sample.snapshot>=right][:3]
    group = before+after
    if len(before)<2 or len(after)<2 or not group[0].link:
        return None
    if any(r.link!=group[0].link or r.offset_m is None or r.across_mps is None for r in group):
        return None
    def corrected(part,lag):
        return mean(r.offset_m+(lag*r.across_mps if r.sample.snapshot>=model.clock.right else 0.)
                    for r in part)
    # The change of means is affine, so checking the endpoints suffices.
    if min(sign*(corrected(after,t)-corrected(before,t)) for t in (lo,hi))<=2.:
        return None
    return group[0].link,tuple(r.sample.snapshot for r in group)


def asynchronous(rows,event,now,policy='unknown',scale=2.58):
    if policy not in ('unknown','shared','independent') or not isfinite(scale) or scale<=0:
        raise ValueError('invalid interval request')
    if not event or event.kind!='time' or not isfinite(now) or event.available>now:
        return None
    rows = [r for r in rows if r.sample.available<=now]
    if not rows or now-rows[-1].sample.snapshot>2.75:
        return None
    cross = {}
    choices = contrasts([r.sample for r in rows],cross)
    clocks = [k for k in choices if k.left<event.through and event.after<k.right]
    if not clocks or clocks[0].left>event.after or clocks[-1].right<event.through:
        return None
    lo,hi = event.lag_s-scale*event.lag_sigma_s,event.lag_s+scale*event.lag_sigma_s
    if policy=='unknown':
        lo,hi = min(0.,lo),max(0.,hi)
    elif policy=='independent':
        lo = hi = 0.
    fits = [pair(k,j,cross) for k in clocks for j in choices]
    best = min(m.cost(m.vertex(lo,hi)) for m in fits)
    kept = [(m,result) for m in fits if (result:=m.feasible(lo,hi,best+scale**2)) is not None]
    low = min(out[2] for _,out in kept)
    high = max(out[3] for _,out in kept)
    sign = 1 if low>0 else -1 if high<0 else 0
    evidence = set()
    link = None
    if sign:
        for m,(a,b,_,_) in kept:
            vote = support(rows,m,a,b,sign)
            if vote is None or (link is not None and vote[0]!=link):
                evidence.clear()
                break
            link,times = vote
            evidence.update(times)
    return Interval(low,high,.5*(low+high),sign,bool(evidence),len(kept),
                    rows[-1].sample.snapshot,tuple(sorted(evidence)))
