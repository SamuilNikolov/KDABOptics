"""Independent set consistency and changes in report trajectories on synchronized cohorts."""
from collections import deque
from math import dist,hypot
from statistics import median

import numpy as np

from .compare import separation
from .integrity import ANGLE, GAP, bottleneck


class Cohort:
    """Require a complete roster. A gap or partial group cannot establish displacement."""
    def __init__(self,keys):
        self.keys = tuple(sorted(keys))
        if not self.keys or len(set(self.keys))!=len(self.keys) or not all(self.keys):
            raise ValueError('supply distinct cohort IDs')
        self.last = -np.inf
        self.packet = -np.inf
        self.ages = {}
        self.group = ()
        self.history = deque(maxlen=7)
        self.individual = {}
        self.positions = {k:deque(maxlen=8) for k in self.keys}
        self.measured = {}

    def step(self,t,obs,reports,checks):
        if not np.isfinite(t) or t<=self.last:
            raise ValueError('non-increasing time')
        if [o['track'] for o in obs]!=[r['track'] for r in checks]:
            raise ValueError('different observation order')
        self.last = t
        for k,p in reports.items():
            if k in self.positions:
                q = self.positions[k]
                if q and p['t']<=q[-1][0]:
                    continue
                if q and p['t']-q[-1][0]>.35:
                    q.clear()
                q.append((p['t'],np.asarray(p['enu'])))
        missing = [k for k,q in self.positions.items() if not q or t-q[-1][0]>=GAP]
        out = dict(status='awaiting_cohort',missing=missing)
        if missing:
            out['status'] = 'all_unavailable' if len(missing)==len(self.keys) else 'partial_unavailable'
        if set(reports)!=set(self.keys) or min(p['t'] for p in reports.values())<=self.packet:
            return out
        if t-self.packet>.35:
            self.ages.clear()
            self.measured.clear()
            self.history.clear()
            self.individual.clear()
        self.packet = max(p['t'] for p in reports.values())
        self.ages = {o['track']:self.ages.get(o['track'],0)+1 for o in obs}
        stable = [o for o in obs if self.ages[o['track']]>=4]
        group = tuple(sorted(o['track'] for o in stable))
        if group!=self.group:
            self.group = group
            self.history.clear()
        out.update(tracks=len(stable),status='insufficient_tracks')
        previous = self.individual
        self.individual = {}
        if stable and len(stable)<=len(reports):
            # A new assignment may be chosen at every epoch, independently of locks.
            angles = np.array([[separation(o,reports[k]['enu']) for k in self.keys] for o in stable])
            ranges = np.array([[dist(o['eye_enu'],reports[k]['enu']) for k in self.keys] for o in stable])
            limits = np.maximum(ANGLE,np.degrees(np.arctan2(6.,ranges)))
            # Point-to-forward-ray distance. A report behind the observer is never a fit.
            transverse = ranges*np.sin(np.radians(np.minimum(angles,90.)))
            normalized = angles/limits
            score = bottleneck(normalized)
            self.history.append(score>1.)
            # A single row with no possible report proves the whole matching infeasible.
            # Preserve that proof across unrelated track losses, never across its own gap.
            isolated = []
            for o,values in zip(stable,normalized,strict=True):
                track = o['track']
                votes = previous.get(track,deque(maxlen=7))
                votes.append(bool(np.min(values)>1.))
                self.individual[track] = votes
                if votes[-1] and sum(votes)>=6:
                    isolated.append(track)
            out.update(best_worst_deg=bottleneck(angles),best_worst_m=bottleneck(transverse),normalized=score,
                       failures=sum(self.history),samples=len(self.history),isolated_tracks=isolated,
                       status=('set_mismatch' if isolated or (sum(self.history)>=6 and self.history[-1])
                               else 'pending' if score>1. else 'set_compatible'))
        # Report-only motion jumps and separate, conditional corroboration by optical range.
        old = self.measured
        self.measured = {}
        changes = {}
        for o,r in zip(obs,checks,strict=True):
            k = r['report_id']
            if not k or 'residual' not in r:
                continue
            link = (o['track'],k,o.get('visual_model'))
            hist = old.get(link,deque(maxlen=8))
            metric = r['residual']
            if r['support']=='unique' and 'range_m' in metric and link[2]:
                hist.append((r['packet_t'],-metric['range_m']))
                self.measured[link] = hist
        for k,q in self.positions.items():
            if len(q)!=8:
                continue
            jump = innovation(q)
            if jump is None:
                continue
            for (_,ident,_),hist in self.measured.items():
                if ident==k and len(hist)==8 and [v[0] for v in hist]==[v[0] for v in q]:
                    errors = [v[1] for v in hist]
                    baseline = median(errors[:5])
                    step = median(errors[5:])-baseline
                    scatter = max(median(abs(v-baseline) for v in errors[:5]),
                                  median(abs(v-baseline-step) for v in errors[5:]))
                    # This tests a CHANGE under the same visual scale, never absolute range.
                    ray = next(o['ray_enu'] for o,r in zip(obs,checks) if r['report_id']==k)
                    along = float(np.dot(jump['delta_enu_m'],ray))
                    agrees = (abs(step)>max(75.,4*scatter) and step*along>0
                              and abs(step-along)<=max(60.,.4*abs(along)))
                    jump.update(optical_range_change_m=step,range_scatter_m=scatter,
                                radial_change_supported=bool(agrees))
            changes[k] = jump
        out['report_jumps'] = changes
        return out


def innovation(samples):
    """Predict three report positions from the preceding five. No camera inputs."""
    stamps = np.array([r[0] for r in samples])
    if len(stamps)!=8 or np.any(np.diff(stamps)<=0):
        raise ValueError('expected eight increasing packets')
    t = stamps-stamps[4]
    pos = np.stack([r[1] for r in samples])
    centered = t[:5]-t[:5].mean()
    velocity = centered@pos[:5]/(centered@centered)
    expected = pos[:5].mean(axis=0)+(t-t[:5].mean())[:,None]*velocity
    difference = pos-expected
    if np.linalg.norm(difference[5])<25.:
        return None
    shift = np.median(difference[5:],axis=0)
    size = float(np.linalg.norm(shift))
    if size<25. or np.max(np.linalg.norm(difference[5:]-shift,axis=1))>max(12.,.20*size):
        return None
    return dict(delta_enu_m=shift.tolist(),magnitude_m=size,horizontal_m=hypot(*shift[:2]),
                onset_s=float(stamps[5]))
