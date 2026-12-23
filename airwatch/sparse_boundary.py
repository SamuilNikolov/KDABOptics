"""Optional single-interval check against a bounded velocity bias."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines
from .freshness import Stream
from .sparse_motion import dot,average
from .sparse_support import DirectionCheck


def boundary(a,b,jump,bias=5.):
    """Least signed position change over all endpoint ages and speed errors."""
    axis = jump['axis_enu']
    v = dot(average([a.speed,b.speed]),axis)
    shortest = b.t-a.t-b.uncertainty
    longest = b.t-a.t+a.uncertainty
    if shortest<=0. or v<=bias:
        return None
    change = dot(b.point,axis)-dot(a.point,axis)
    if jump['estimate_m']>0:
        return change-(v+bias)*longest
    return (v-bias)*shortest-change


class BoundaryCheck(DirectionCheck):
    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        m = row['motion']
        # The evidence queue contains this same motion object whenever
        # the current bearing is usable. Save the boundary at proposal time.
        if m:
            margin = boundary(self.fixes[-3],self.fixes[-2],m)
            m['boundary_m'] = margin
            m['abrupt'] = bool(m['flag'] and margin is not None and margin>6.)
        for test in row['direction_checks']:
            proposal = self.evidence[1-test['count']][2]
            test['abrupt'] = proposal['abrupt']
            test['boundary_m'] = proposal['boundary_m']
            test['joint'] = test['count']==3 and test['supports_direction'] and proposal['abrupt']
        return row


def reader(target,uncertainty=.6,sigma=3.):
    s = Stream(target,1,uncertainty)
    s.monitor = BoundaryCheck(sigma)
    return s


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True)
    p.add_argument('--events',type=Path)
    p.add_argument('--uncertainty-ms',type=int,default=600)
    p.add_argument('--position-sigma-m',type=float,default=3.)
    args = p.parse_args()
    stream = reader(args.id,args.uncertainty_ms/1000.,args.position_sigma_m)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for r in stream.run(lines(src)):
            print(json.dumps(r,allow_nan=False),flush=True)
    print(json.dumps(dict(stream.counts,pending_reports=len(stream.pending),health=stream.health())),file=sys.stderr)
