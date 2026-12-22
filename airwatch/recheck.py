"""Optional image search at recent unmatched tracks. Never synthesize a detection."""
from dataclasses import dataclass
import numpy as np

from .images import extract
from .infer import Box,decode,fuse


@dataclass
class Rechecked(Box):
    """An image-based measurement that cannot extend the search horizon."""


def confirm(observation,counts,required):
    """Require repeated full-frame localizations before releasing a type or pose."""
    key = observation['track']
    n = counts.get(key,0)+int(not observation.get('rechecked',False))
    counts[key] = n
    observation['independent_hits'] = n
    if n<required:
        observation.update(model=None,visual_model=None,conditional_span_m=None,family=None,
                           status='bearing_only',metric=None,attitude=None)
        observation.pop('size_range_m',None)
        # Candidate and score remain available as unconfirmed diagnostics.
    return n


def windows(track,t,scale,shape):
    history = track.history
    if len(history)<4 or not 0<t-history[-1][0]<.35:
        return []
    recent = [(stamp,b) for stamp,b in history[-12:]
              if t-stamp<.35 and not isinstance(b,Rechecked)]
    if not recent:
        return []
    stamp,last = history[-1]
    # Same bounded extrapolation as Tracker.cost. Use it only to place crops.
    prev,box = history[-min(6,len(history))]
    projected = last.center+(last.center-box.center)*min(2.,(t-stamp)/(stamp-prev))
    x,y = (projected+.5)*scale-.5
    if not (0<=x<shape[1] and 0<=y<shape[0]):
        return []
    width = float(np.median([b.width for _,b in recent[-5:]]))*scale
    return [(x,y,width*s) for s in (.78,.94,1.1,1.28)]


def recover(detector,tracker,boxes,t):
    """After ordinary assignment, try up to two tracks in one fixed batch."""
    if detector.planes is None:
        return []
    active = tracker.tracks
    scale = detector.scale
    candidates = []
    for track in sorted(active,key=lambda tr:(-tr.history[-1][0],-len(tr.history),tr.ident)):
        params = windows(track,t,scale,detector.planes[0].shape)
        if params:
            candidates.append((track,params))
        if len(candidates)==2:
            break
    if not candidates:
        return []
    batch = [extract(detector.planes,*v) for _,params in candidates for v in params]
    outputs = detector.net(batch)
    recovered = []
    for i,(track,params) in enumerate(candidates):
        votes = [b for b in decode(params,outputs[i*4:i*4+4]) if b.prob.sum()>=.65]
        if len(votes)<2:
            continue
        best = max(votes,key=lambda b:b.prob.sum())
        support = [b for b in votes if b.distance(best)<.20]
        if len(support)<2:
            continue
        b = fuse(support)
        if not np.isfinite(b.prob).all() or b.prob.sum()<.73:
            continue
        if scale!=1.:
            b.center = (b.center+.5)/scale-.5
            b.anchor = (b.anchor+.5)/scale-.5
            b.width /= scale
            b.height /= scale
        if track.cost(t,b)>.31 or any(b.distance(o)<.38 for o in boxes):
            continue
        # Avoid assigning an ambiguous observation through a close crossing.
        if any(other is not track and other.history[-1][0]<t and other.cost(t,b)<.35
               for other in active):
            continue
        if any(b.distance(tr.history[-1][1])<.38 for tr in recovered):
            continue
        track.push(t,Rechecked(**vars(b)))
        recovered.append(track)
    return recovered
