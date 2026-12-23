"""History of signed report-minus-camera discrepancies on one linked track.

The attitude fields are optional simulator metadata. The two geometric fields
require an unaided optical scale. A missing value breaks only its own history.
"""
from collections import deque
import math
from statistics import median

ANGLES = ('heading_deg','pitch_deg','roll_deg')
FIELDS = (*ANGLES,'height_m','range_m')
# Development comparisons only. These limits are not operational tolerances.
THRESHOLDS = dict(heading_deg=(5.,10.),pitch_deg=(3.,5.),roll_deg=(2.,5.),
                  height_m=(5.,10.),range_m=(50.,100.))
RECENT = 5
EARLIER = 10


def wrap(x):
    return (x+180.)%360.-180.


def residuals(report,observation,distance):
    """Return only fields supported independently by the two sources."""
    result = {}
    pose = observation.get('attitude') or {}
    for k in ANGLES:
        if report.get(k) is not None and pose.get(k) is not None:
            result[k] = wrap(report[k]-pose[k])
    metric = observation.get('metric') or {}
    if metric.get('method')=='frontal_span':
        if report.get('h') is not None and metric.get('ellipsoid_m') is not None:
            result['height_m'] = report['h']-metric['ellipsoid_m']
        if distance is not None and metric.get('range_m') is not None:
            if not 0<distance<math.inf or not 0<metric['range_m']<math.inf:
                raise ValueError('expected positive finite ranges')
            result['range_m'] = distance-metric['range_m']
    if not all(math.isfinite(v) for v in result.values()):
        raise ValueError('nonfinite pose discrepancy')
    return result


def center(values,angular):
    """Median on a short angular arc. Withhold direction on a split population."""
    if not angular:
        return median(values)
    anchor = values[0]
    values = [wrap(v-anchor) for v in values]
    if max(values)-min(values)>=180.:
        return None
    return wrap(anchor+median(values))


class PoseHistory:
    """Compare a persistent residual and a recent change against an earlier local baseline.

    The caller supplies a new link identity on reacquisition. All samples refer
    to distinct reports. Return the complete supporting index interval for audit.
    """
    def __init__(self,hz=5):
        if hz not in (1,2,5,10):
            raise ValueError('unsupported report rate')
        self.gap = 1.5/hz
        self.last = -math.inf
        self.count = 0
        self.link = None
        self.history = {k:deque(maxlen=RECENT+EARLIER) for k in FIELDS}

    def step(self,t,link,values):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('expected increasing report times')
        if (set(values)-set(FIELDS) or not all(math.isfinite(v) for v in values.values())
                or link is None and values):
            raise ValueError('invalid or unlinked residual')
        reset = t-self.last>self.gap or link!=self.link
        self.last,self.link = t,link
        i = self.count
        self.count += 1
        out = {}
        for k,q in self.history.items():
            if reset or k not in values:
                q.clear()
            if k not in values:
                continue
            q.append(values[k])
            if len(q)<RECENT:
                continue
            angular = k in ANGLES
            a = list(q)
            fresh = center(a[-RECENT:],angular)
            if fresh is None:
                continue
            out[k,'level'] = dict(first=i-RECENT+1,last=i,value=fresh)
            if len(q)==q.maxlen:
                prior = center(a[:-RECENT],angular)
                if prior is not None:
                    d = fresh-prior
                    out[k,'change'] = dict(first=i-len(q)+1,last=i,value=wrap(d) if angular else d)
        return out
