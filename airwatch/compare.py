"""Downstream association with a time-aligned, independent set of reports.

No report ever enters a visual model. This is an offline research instrument.
The first association assumes a trusted interval. Missing or ambiguous evidence
cannot certify agreement.
"""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment

from sitegeo import enu, llh
from .geometry import unit


class Reports:
    def __init__(self, max_gap=.5):
        if not 0 < max_gap <= 5:
            raise ValueError('provide a positive maximum gap of at most 5 s')
        self.max_gap = max_gap
        self.stamps = defaultdict(list)
        self.points = defaultdict(list)

    def add(self, row):
        name = row['id']
        if not isinstance(name,str) or not name or len(name)>80:
            raise ValueError('invalid report ID')
        values = [row[k] for k in ('t','lon','lat','h')]
        if any(type(x) not in (int,float) or not np.isfinite(x) for x in values):
            raise ValueError('invalid report fields')
        t,x,y,z = values
        if not -180<=x<=180 or not -90<=y<=90 or not -2000<=z<=60000:
            raise ValueError('invalid WGS84 coordinates')
        ts = self.stamps[name]
        if ts and t<=ts[-1]:
            raise ValueError('report times must increase for each ID')
        ts.append(t)
        self.points[name].append(enu(x,y,z))

    @classmethod
    def load(cls,path,max_gap=.5):
        obj = cls(max_gap)
        with Path(path).open(encoding='utf8') as f:
            for line in f:
                if line.strip():
                    obj.add(json.loads(line))
        return obj

    def at(self,t):
        if not np.isfinite(t):
            raise ValueError('invalid time')
        result = {}
        for key,ts in self.stamps.items():
            i = bisect_left(ts,t)
            p = self.points[key]
            if i<len(ts) and ts[i]==t:
                result[key]=p[i]
            elif 0<i<len(ts) and ts[i]-ts[i-1]<=self.max_gap:
                weight = (t-ts[i-1])/(ts[i]-ts[i-1])
                result[key] = p[i-1]*(1-weight)+p[i]*weight
        return result


@dataclass
class Lock:
    last: float
    key: str = ''
    votes: int = 0
    consecutive: int = 0

    @property
    def locked(self):
        return self.votes>=4


def separation(obs, position):
    delta = position-np.asarray(obs['eye_enu'])
    if np.linalg.norm(delta)<1:
        return 180.
    return float(np.degrees(np.arccos(np.clip(unit(delta)@obs['ray_enu'],-1,1))))


class Compare:
    def __init__(self, gate_deg=.35, tolerance_deg=.16, margin_deg=.08):
        if not 0<tolerance_deg<=gate_deg<90 or not 0<=margin_deg<gate_deg:
            raise ValueError('invalid comparison gates')
        self.gate = gate_deg
        self.tolerance = tolerance_deg
        self.margin = margin_deg
        self.locks = {}
        self.last = -np.inf

    def step(self,t,observations,reports,lens=None):
        if not np.isfinite(t) or t<=self.last:
            raise ValueError('time discontinuity: start a new comparison')
        self.last = t
        ids = [o['track'] for o in observations]
        if len(ids)!=len(set(ids)):
            raise ValueError('track IDs must be unique within a sensor')
        self.locks = {k:v for k,v in self.locks.items() if t-v.last<.65}
        taken = {l.key for l in self.locks.values() if l.locked}
        candidates = sorted(set(reports)-taken)
        free = [o for o in observations if not self.locks.setdefault(o['track'],Lock(t)).locked]
        assigned = {}
        if free and candidates:
            cost = np.array([[separation(o,reports[k]) for k in candidates] for o in free])
            for i,j in zip(*linear_sum_assignment(np.where(cost<=self.gate,cost,1e4))):
                d = cost[i,j]
                # Decline close angular crossings on either side of the assignment.
                if d>self.gate or (cost[i]<=d+self.margin).sum()!=1 or (cost[:,j]<=d+self.margin).sum()!=1:
                    continue
                assigned[free[i]['track']] = candidates[j]
        output = []
        for o in observations:
            k = o['track']
            lock = self.locks[k]
            if t-lock.last>.26:
                lock.consecutive=0
                if not lock.locked:
                    lock.votes=0
            lock.last=t
            if not lock.locked:
                ident = assigned.get(k,'')
                lock.votes = (lock.votes+1 if ident==lock.key else 1) if ident else 0
                lock.key = ident
            record = dict(track=k,report_id=lock.key if lock.locked else None,status='unassociated')
            output.append(record)
            if not lock.locked:
                if not reports:
                    record['status']='no_report'
                elif lock.votes:
                    record['status']='acquiring'
                continue
            if lock.key not in reports:
                lock.consecutive = 0
                record['status']='missing_report'
                continue
            pos = reports[lock.key]
            d = separation(o,pos)
            lock.consecutive = lock.consecutive+1 if d>self.tolerance else 0
            record.update(angle_deg=d,status=('angular_disagreement' if lock.consecutive>=3 else
                                             'pending' if lock.consecutive else 'within_angular_gate'))
            if lens is not None and 'anchor_px' in o:
                projected,valid = lens.project(pos)
                record['report_in_view'] = bool(valid)
                if valid:
                    record.update(report_px=projected.tolist(),
                                  image_residual_px=float(np.linalg.norm(projected-o['anchor_px'])))
            if o.get('metric'):
                point = o['metric']['enu_m']
                delta = np.subtract(point,pos)
                record.update(horizontal_residual_m=float(np.linalg.norm(delta[:2])),
                              height_residual_m=float(llh(point)[2]-llh(pos)[2]),
                              distance_residual_m=float(np.linalg.norm(delta)))
        return output
