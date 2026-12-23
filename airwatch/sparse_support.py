"""Experimental signed camera evidence for a one-hertz report jump."""
import argparse
from collections import deque
import json
from math import hypot
from pathlib import Path
import sys

from .arrival import lines
from .freshness import measure,Stream
from .sparse_motion import SparseMotion,dot,unit


def projection(camera,key,fix):
    """Envelope across possible exposures for the direction implied by velocity."""
    if not fix.speed or not 8.<=hypot(*fix.speed)<=90.:
        return None
    axis = unit(fix.speed)
    track,epoch,eye = key
    lows,highs,scales = [],[],[]
    for _,dt,e,obs in camera.window(fix.t-fix.uncertainty,fix.t):
        if e!=epoch or track not in obs or obs[track][0]!=eye:
            return None
        basis = obs[track]
        d = measure(fix.point,basis)
        if d is None:
            return None
        direction = tuple(dot(axis,x) for x in basis[2:])
        scale = hypot(*direction)
        if scale<.06:
            return None
        offset = dot(direction,d)/scale
        margin = dt*(hypot(*fix.speed)*scale+2.)
        lows.append(offset-margin)
        highs.append(offset+margin)
        scales.append(scale)
    if not lows:
        return None
    return min(lows),max(highs),min(scales)


class DirectionCheck(SparseMotion):
    def __init__(self,sigma=3.):
        super().__init__(sigma)
        self.evidence = deque(maxlen=4)
        self.active_link = None

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['direction_checks'] = []
        if self.key is None or 'track' not in row:
            self.evidence.clear()
            return row
        key = self.key,self.start
        if key!=self.active_link or (self.evidence and fix.t-self.evidence[-1][0]>2.25):
            self.evidence.clear()
        self.active_link = key
        value = projection(camera,self.key,fix)
        if value is None:
            self.evidence.clear()
            return row
        self.evidence.append((fix.t,value,row['motion']))
        for n in range(2,len(self.evidence)+1):
            part = list(self.evidence)[-n:]
            # The proposed jump must precede the first of these observations.
            # Never scan later reports for a more convenient sign.
            jump = part[1][2]
            if jump is None or not jump['flag'] or jump['first_after_s']!=part[0][0]:
                continue
            sign = 1 if jump['estimate_m']>0 else -1
            edge = sum((v[0] if sign>0 else -v[1]) for _,v,_ in part)/n
            row['direction_checks'].append(dict(
                count=n,signed_step_m=jump['estimate_m'],start_s=part[0][0],
                minimum_projection=min(v[2] for _,v,_ in part),
                support_m=edge,supports_direction=edge>3.))
        return row


def reader(target,uncertainty=.6,sigma=3.):
    s = Stream(target,1,uncertainty)
    s.monitor = DirectionCheck(sigma)
    return s


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True)
    p.add_argument('--events',type=Path)
    p.add_argument('--uncertainty-ms',type=int,default=600)
    p.add_argument('--position-sigma-m',type=float,default=3.)
    args = p.parse_args()
    s = reader(args.id,args.uncertainty_ms/1000.,args.position_sigma_m)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for r in s.run(lines(src)):
            print(json.dumps(r,allow_nan=False),flush=True)
    print(json.dumps(dict(s.counts,pending_reports=len(s.pending),health=s.health())),file=sys.stderr)
