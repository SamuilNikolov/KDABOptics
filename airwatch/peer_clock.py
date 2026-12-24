"""Estimate changes in a shared gateway delay from other aircraft in a short window."""
from dataclasses import dataclass
from math import hypot,isfinite
from statistics import median

from .epoch_shift import optical
from .freshness import Monitor
from .sparse_motion import dot,unit

MODES = ('declared','rays','velocity','linked')
MAX_AGE = .95
SETTLE = .85


@dataclass(frozen=True)
class Vote:
    source: str
    snapshot: float
    available: float
    motion: float | None
    image: float | None
    linked: bool


class PeerTrack:
    """Integrate reported velocity and associate a separate causal camera track.

    The first three usable measurements set the origin for drift. A new
    instance represents a new peer or a new short observation window.
    """
    def __init__(self,source):
        self.source = source
        self.monitor = Monitor(1)
        self.restart()

    def restart(self):
        self.previous = None
        self.origin = None
        self.integral = [0.,0.,0.]
        self.initial = []
        self.image_initial = []
        self.link = None

    def push(self,snapshot,fix,camera,now):
        if not fix.t<=snapshot<=fix.arrival<=now:
            raise ValueError('invalid peer timing')
        row = self.monitor.push(fix,camera,now)
        if (not fix.point or not fix.speed or not 8.<=hypot(*fix.speed)<=90.
                or row['status'] in ('unchanged_fix','no_fix','stale')):
            self.restart()
            return None
        if self.previous:
            dt = fix.t-self.previous.t
            if not .25<=dt<=3.25:
                self.restart()
            else:
                for j in range(3):
                    self.integral[j] += dt*.5*(fix.speed[j]+self.previous.speed[j])
        if self.previous is None:
            self.origin = fix.point
        self.previous = fix
        speed = hypot(*fix.speed)
        axis = unit(fix.speed)
        error = [a+b-c for a,b,c in zip(self.origin,self.integral,fix.point)]
        lag = dot(axis,error)/speed
        if len(self.initial)<3:
            self.initial.append(lag)
        motion = lag-median(self.initial) if len(self.initial)==3 else None
        key = self.monitor.key if 'track' in row else None
        link = (key,self.monitor.start) if key else None
        if link!=self.link:
            self.image_initial = []
            self.link = link
        linked = bool(key and self.monitor.anchors>=2)
        residual = optical(camera,key,fix) if key else None
        image = None
        if residual is not None:
            direction = unit([a-b for a,b in zip(fix.point,key[2])])
            projected = speed*max(0.,1.-dot(direction,axis)**2)**.5 if direction else 0.
            if projected>=4.:
                seconds = -residual/projected
                if len(self.image_initial)<3:
                    self.image_initial.append(seconds)
                if linked and len(self.image_initial)==3:
                    image = seconds-median(self.image_initial)
        return Vote(self.source,snapshot,now,motion,image,linked)


def candidates(target,mode,snapshot,now,votes):
    """Choose at most one vote per external source available by this decision."""
    if mode not in MODES:
        raise ValueError('unknown timing estimator')
    chosen = {}
    for v in votes:
        if v.source==target or v.available>now or not -.45<=snapshot-v.snapshot<=1.15:
            continue
        if mode=='linked' and not v.linked:
            continue
        value = v.image if mode=='rays' else v.motion
        if value is None or not isfinite(value):
            continue
        entry = (abs(snapshot-v.snapshot),v.available,value)
        if v.source not in chosen or entry<chosen[v.source]:
            chosen[v.source] = entry
    return [v[2] for v in chosen.values()]


class PeerClock:
    """Correct an age increase only. This assumes the target shares the peers' cache."""
    def __init__(self,target,mode):
        if mode not in MODES:
            raise ValueError('unknown timing estimator')
        self.mode = mode
        self.target = target
        self.recent = []
        self.now = float('-inf')

    def update(self,snapshot,declared,now,votes):
        if not (isfinite(now) and self.now<=now and snapshot<=now and 0<=snapshot-declared<=MAX_AGE):
            raise ValueError('bad target clock or decision order')
        self.now = now
        if self.mode=='declared':
            return declared,0
        values = candidates(self.target,self.mode,snapshot,now,votes)
        previous = [v for t,v in self.recent if 0<snapshot-t<=2.1]
        result = median(previous) if previous else 0.
        if len(values)>=2:
            centre = median(values)
            trimmed = [v for v in values if abs(v-centre)<=.24]
            if len(trimmed)>=2:
                current = median(trimmed)
                correction = max(0.,min(.75,current)) if current>.12 else 0.
                self.recent.append((snapshot,correction))
                self.recent = self.recent[-6:]
                if not previous or abs(result-correction)>.2:
                    result = correction
                else:
                    result = .5*(result+correction)
        return max(snapshot-MAX_AGE,declared-result),len(values)
