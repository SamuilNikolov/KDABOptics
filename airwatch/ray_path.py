"""Check optical motion against a trajectory integrated from reported velocity."""
from collections import deque
from math import hypot,sqrt
from statistics import median

from .epoch_shift import HISTORY
from .ray_change import RayChange
from .sparse_motion import dot,unit

FIELDS = ('pre_noise','projected','path_change','path_gain','coherence',
          'level','contrast','baseline','dispersion','support')
METHODS = ('level','difference','soft','path','path_level','logistic','paired')


def bearing(camera,key,fix):
    """Use a delivered exposure and freeze it before the camera history expires."""
    if key is None:
        return None
    samples = camera.window(fix.t,fix.t)
    if not samples:
        return None
    t,_,epoch,obs = samples[0]
    track,expected,eye = key
    axes = obs.get(track)
    if epoch!=expected or not axes or axes[0]!=eye:
        return None
    axis = unit(fix.speed)
    if axis is None:
        return None
    ray = axes[1]
    along = dot(axis,ray)
    transverse = tuple(v-along*u for v,u in zip(axis,ray,strict=True))
    strength = hypot(*transverse)
    # A genuinely radial direction has no usable signed image component.
    if strength<1.e-4:
        return None
    return t,unit(transverse),strength


def propagate(fixes,ref):
    """Use only the anchor position and integrate velocities both ways from it."""
    route = [None]*len(fixes)
    route[ref] = fixes[ref].point
    for direction in (-1,1):
        for i in range(ref+direction,-1 if direction<0 else len(fixes),direction):
            j = i-direction
            prev,current = fixes[j],fixes[i]
            dt = current.t-prev.t
            route[i] = tuple(p+.5*dt*(u+v) for p,u,v in zip(
                route[j],prev.speed,current.speed,strict=True))
    return route


def mad(values):
    centre = median(values)
    return 1.4826*median(abs(x-centre) for x in values)


def features(buffer,samples,k,estimate):
    """The alternatives use the same rays, anchor, velocity history and split.

    Positive path_change means that the image moved with the proposed step.
    A positive gain favors a smooth image trajectory. The geometric terms
    stay in the image plane even for nearly head-on views.
    """
    if len(buffer)!=len(samples):
        raise ValueError('inconsistent ray history')
    fixes,links,_ = zip(*buffer)
    link = links[-1]
    if link is None or k<2 or len(buffer)-k<3 or not estimate:
        return None
    left = k
    while left>0 and links[left-1]==link and samples[left-1] is not None:
        left -= 1
    if k-left<2 or any(v!=link for v in links[k:]) or any(s is None for s in samples[k:]):
        return None
    eye = link[0][2]
    route = propagate(fixes,k-1)
    sign = 1. if estimate>0. else -1.
    raw,smooth,predicted,ranges = [],[],[],[]
    for i in range(left,len(buffer)):
        f = fixes[i]
        exposure,direction,projection = samples[i]
        def vector(point):
            return tuple(x-y+(exposure-f.t)*v for x,y,v in zip(point,eye,f.speed,strict=True))
        p = vector(route[i])
        ranges.append(hypot(*p))
        smooth.append(sign*dot(p,direction))
        raw.append(sign*dot(vector(f.point),direction))
        predicted.append(abs(estimate)*projection)
    boundary = k-left
    bias = median(smooth[:boundary])
    background = median(raw[:boundary])
    change = [bias-x for x in smooth[boundary:]]
    gains = [abs(x-y)-abs(x) for x,y in zip(change,predicted[boundary:],strict=True)]
    # Compare the predicted displacement to optical scatter and uncertainty in
    # the propagated route. The floor grows with range and integration time.
    dt = median(f.t-fixes[k-1].t for f in fixes[k:])
    floor = hypot(.00020*median(ranges),.35*sqrt(dt),.3)
    sigma = hypot(floor,mad(smooth[:boundary]))
    raw_level = median(raw[boundary:])
    return dict(pre_noise=sigma,projected=median(predicted[boundary:])/sigma,
                path_change=median(change)/sigma,path_gain=median(gains)/sigma,
                coherence=sum(x>0 for x in gains)/len(gains),
                level=raw_level/sigma,contrast=(raw_level-background)/sigma,
                baseline=background/sigma,dispersion=mad(change)/sigma,
                support=min(1.,boundary/4.))


def decide(row,model=None):
    estimates = row['candidates'].get('4.4',{})
    out = {name:estimates[name] for name in ('level','difference') if name in estimates}
    x = row.get('path')
    if not x:
        return out
    size = estimates['motion']
    if min(x['level'],x['contrast'])>.35*x['projected']+.35:
        out['soft'] = size
    if x['path_gain']>.60 and x['coherence']>.5:
        out['path'] = size
        if x['level']>.5:
            out['path_level'] = size
    if model is not None:
        for name in model.accept([x[k] for k in FIELDS]):
            out[name] = size
    return out


class PathMonitor(RayChange):
    def __init__(self,model=None):
        super().__init__()
        self.rays = deque(maxlen=HISTORY)
        self.classifier = model

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        if len(self.buffer)<=1:
            self.rays.clear()
        if self.buffer:
            key = self.key if self.buffer[-1][1] else None
            self.rays.append(bearing(camera,key,fix))
        if len(self.rays)!=len(self.buffer):
            raise RuntimeError('out of sync')
        row['path'] = None
        if '4.4' in row['candidates']:
            m = row['change']
            row['path'] = features(self.buffer,list(self.rays),m['before'],m['estimate_m'])
        row['path_checks'] = decide(row,self.classifier)
        return row
