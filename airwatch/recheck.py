"""Optional image search at recent unmatched tracks. Never synthesize a detection."""
from dataclasses import dataclass
from collections import deque
import numpy as np

from .infer import Box,decode,fuse,classify_windows


@dataclass
class Rechecked(Box):
    """An image-based measurement that cannot extend the search horizon."""


def withhold(observation):
    observation.update(model=None,visual_model=None,conditional_span_m=None,family=None,
                       status='bearing_only',metric=None,attitude=None)
    observation.pop('size_range_m',None)
    # Candidate and score remain available as unconfirmed diagnostics.


def frame_clearance(o,width,height):
    """Minimum signed space from the estimated box to a sensor boundary, in box units."""
    x,y = o['center_px']
    w,h = o['width_px'],o['height_px']
    if min(w,h,width,height)<=0 or not np.isfinite([x,y,w,h,width,height]).all():
        raise ValueError('invalid sensor or detection geometry')
    return min((x+.5)/w,(width-.5-x)/w,(y+.5)/h,(height-.5-y)/h)-.5


def check_frame(o,width,height,margin):
    if not 0<=margin<=.5:
        raise ValueError('frame margin must be in [0, 0.5]')
    if frame_clearance(o,width,height)<margin:
        o['frame_limited'] = True
        withhold(o)
        o.pop('retained',None)
        o.pop('sustained',None)


def check_floor(o,min_msl_m):
    """Veto a reported position below a user-specified local lower bound."""
    if not np.isfinite(min_msl_m):
        raise ValueError('invalid site floor')
    if o['metric'] is None:
        return
    height = o['metric']['approx_msl_m']
    if not np.isfinite(height):
        raise ValueError('invalid estimated altitude')
    if height<min_msl_m:
        o['below_floor'] = True
        withhold(o)
        o.pop('retained',None)
        o.pop('sustained',None)


def confirm(observation,counts,required):
    """Require repeated full-frame localizations before releasing a type or pose."""
    key = observation['track']
    n = counts.get(key,0)+int(not observation.get('rechecked',False))
    counts[key] = n
    observation['independent_hits'] = n
    if n<required:
        withhold(observation)
    return n


def early_margin(scores,age,seconds=1.5):
    """Require a wider gap between the best two outline scores on a new track."""
    if age>=seconds:
        return True
    first,second = sorted(scores.values(),reverse=True)[:2]
    return first-second>=.18+.32*(1-age/seconds)


class Retention:
    """Only strong calls can refresh the retention window."""
    def __init__(self):
        self.support = {}

    def prune(self,active):
        self.support = {k:self.support[k] for k in active if k in self.support}

    def eligible(self,ident,t):
        prev = self.support.get(ident)
        if prev and t-prev[1]<=.35 and t-prev[2]<=1.5 and prev[3]>=5:
            return prev[0]
        return None

    def step(self,o,t,accepted,scale):
        ident = o['track']
        prev = self.support.get(ident)
        candidate = o['candidate']
        if prev and (candidate!=prev[0] or t-prev[1]>.35 or t-prev[2]>1.5):
            self.support.pop(ident)
            prev = None
        if accepted:
            n = prev[3]+1 if prev else 1
            self.support[ident] = (accepted,t,t,n)
            return None
        if prev is None:
            return None
        self.support[ident] = (candidate,t,prev[2],prev[3])
        if prev[3]<5 or o['clutter_check'] or o['width_px']*scale<60:
            return None
        first,second = sorted(o['model_scores'].values(),reverse=True)[:2]
        if first<.39 or first-second>=.18 or o['model_scores'][candidate]!=first:
            return None
        return first-second


class SustainedMargin:
    """Evidence for one unchanged visual leader across continuous observations."""
    def __init__(self):
        self.state = {}

    def prune(self,t):
        self.state = {k:v for k,v in self.state.items() if 0<t-v[1]<=.15}

    def eligible(self,key,t,rechecked):
        prior = self.state.get(key)
        if not prior or rechecked:
            return None
        name,last,start,hits,strong = prior
        # The current direct detection supplies the twelfth hit. describe()
        # still checks its candidate, probability, outline, width and margin.
        if 0<t-last<=.15 and t-start+1e-8>=3. and hits>=11 and strong>=5:
            return name
        return None

    def step(self,o,t,scale):
        key = o['track']
        name = o['candidate']
        if not name or o['clutter_check'] or o['width_px']*scale<60:
            self.state.pop(key,None)
            return None
        prev = self.state.get(key)
        if not prev or prev[0]!=name or not 0<t-prev[1]<=.15:
            prev = (name,t,t,0,0)
        _,_,start,hits,strong = prev
        if not o.get('rechecked'):
            hits += 1
            strong += int(bool(o['visual_model']) and not o.get('retained') and not o.get('sustained'))
        self.state[key] = name,t,start,hits,strong
        return t-start,hits,strong


class StartupMargin:
    def __init__(self):
        self.starts = {}

    def step(self,observations,t,active):
        self.starts = {k:self.starts[k] for k in active if k in self.starts}
        for o in observations:
            age = t-self.starts.setdefault(o['track'],t)
            o['startup_withheld'] = bool(o['visual_model'] and not early_margin(o['model_scores'],age))
            if o['startup_withheld']:
                withhold(o)


def nested(o,others):
    """A small apparent target overlaps a much larger projected silhouette."""
    x,y = o['center_px']
    for other in others:
        w = other['width_px']
        if w<2*o['width_px']:
            continue
        a,b = other['center_px']
        if abs(x-a)<=.55*w and abs(y-b)<=.4*other['height_px']:
            return True
    return False


def moving(samples,gate_scale=1.):
    """Translation or expansion over the recent window, compared to regression jitter."""
    if len(samples)<6:
        return False
    points = np.asarray(samples,float)
    times = points[:,0]
    duration = times[-1]-times[0]
    if duration<.12:
        return False
    relative = (times-times.mean())/duration
    values = points[:,1:]
    avg = values.mean(axis=0)
    width = avg[2]
    delta = relative@values/(relative@relative)
    residual = values-avg-relative[:,None]*delta
    jitter = np.sqrt(np.mean(residual**2,axis=0))
    # The absolute screen position and predicted aircraft type play no role.
    return (np.hypot(*delta[:2])>=max(2./gate_scale,.015*width,1.5*np.hypot(*jitter[:2])) or
            abs(delta[2])>=max(.10*width,4.*jitter[2]))


class ClutterCheck:
    """Withhold labels on unresolved scene motion without altering the detector."""
    def __init__(self,gate_scale=1.):
        self.gate_scale = gate_scale
        self.traces = {}
        self.overlap_until = {}
        self.last = None

    def step(self,observations,t):
        if self.last is not None and (t<=self.last or t-self.last>.45):
            self.traces.clear()
            self.overlap_until.clear()
        self.last = t
        self.traces = {k:q for k,q in self.traces.items() if q and t-q[-1][0]<=1.5}
        self.overlap_until = {k:expiry for k,expiry in self.overlap_until.items() if t<expiry}
        for o in observations:
            trace = self.traces.setdefault(o['track'],deque(maxlen=96))
            while trace and t-trace[0][0]>1.5:
                trace.popleft()
            if not o.get('rechecked'):
                trace.append((t,*o['center_px'],o['width_px']))
            # Keep a short hold across isolated misses of the larger object.
            if nested(o,observations):
                self.overlap_until[o['track']] = t+.15
            reason = ('overlap' if o['track'] in self.overlap_until else
                      'limited_support' if len(trace)<6 else
                      None if moving(trace,self.gate_scale) else 'uncertain_motion')
            o['clutter_check'] = reason
            if reason:
                withhold(o)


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
    windows_to_try = [v for _,params in candidates for v in params]
    outputs = classify_windows(detector.net,detector.planes,windows_to_try)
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
