"""Single-episode replay for ordered, synthetic exposure and report events."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import image_epoch as model


class Reader:
    """One fixed camera, one reported track. All timestamps in local clip seconds."""

    def __init__(self,spec,profile='ms50',method='agreement',budget=model.BUDGETS[0]):
        if profile not in model.SOURCES or method not in model.METHODS or budget not in model.BUDGETS:
            raise ValueError('unknown calibration')
        self.cut = model.validate(spec)['cuts'][profile][method][budget]
        self.sigma = model.measurement(np.empty((0,19)),profile)[1]
        self.method = method
        self.reset()

    def reset(self):
        self.now = -np.inf
        self.frames = {}
        self.previous = None
        self.first = None

    def frame(self,arrival,t,objects):
        if not (0.<=t<=arrival<=20. and arrival>=self.now) or t in self.frames:
            raise ValueError('bad exposure timeline')
        if self.previous is not None and arrival==self.previous[0][0]:
            raise ValueError('deliver tied frames before reports')
        if len(self.frames)>=2048 or len(objects)>model.study.SLOTS:
            raise ValueError('clip capacity exceeded')
        x = np.zeros((model.study.SLOTS,4))
        keys = set()
        for j,(east,north,up,key) in enumerate(objects):
            ray = np.asarray([east,north,up],float)
            if (not 1<=key<=2**31-1 or int(key)!=key or key in keys
                    or not abs(np.linalg.norm(ray)-1.)<1.e-7):
                raise ValueError('expected unit bearing and unique local track number')
            keys.add(key)
            x[j] = (*ray,key)
        self.frames[t] = x
        self.now = arrival

    def score(self,arrays):
        link,screens = model.compare(*arrays,np.zeros(len(arrays[0]),int),self.sigma)
        return link,screens[self.method]

    def report(self,release,api,sample,point,velocity):
        row = np.array([release,api,*point,*velocity],float)
        if (len(point)!=3 or len(velocity)!=3 or not np.isfinite(row).all()
                or not 0.<=release<=20. or api>release or release<self.now
                or np.max(np.abs(row))>1.e6 or (sample is not None and not np.isfinite(sample))):
            raise ValueError('invalid report')
        if self.previous is not None and (self.previous[0][:2]>=row[:2]).any():
            raise ValueError('reports must advance in release and API order')
        if sample is None or sample>release:
            closest = None
        else:
            # Sort by exposure, not delivery. Equal distances favor earlier images.
            best,closest = np.inf,None
            for t in sorted(self.frames):
                delta = abs(t-sample)
                if delta<=model.MAX_OFFSET+1.e-10 and delta<best-1.e-10:
                    best,closest = delta,t
        available = closest is not None
        current = (row,sample if available else 0.,closest if available else 0.,
                   self.frames[closest] if available else np.zeros((model.study.SLOTS,4)),available)
        # Freeze the previous match at the instant it was released.
        window = [current] if self.previous is None else [self.previous,current]
        arrays = [np.stack(x) for x in zip(*window,strict=True)]
        link,(eligible,score,value) = self.score(arrays)
        self.previous = current
        self.now = release
        if self.first is None and eligible[-1] and abs(score[-1])>self.cut:
            self.first = dict(release_s=float(release),exposure_s=float(closest),
                              displacement_m=float(value[-1]),score=float(score[-1]),
                              track=int(link['track'][-1]))
            return self.first
        return None


def demo(amount,lag,missing=False):
    """Exact lateral geometry, stale reports, one permanent along-track step."""
    if not (np.isfinite(amount) and 0.<=lag<=4.8):
        raise ValueError('invalid demo')
    events = []
    for i in range(360):
        t = i/30.
        p = np.array([(t-6.)*40.,1000.,40.])
        events.append((t+.04,0,dict(arrival=t+.04,t=t,
                      objects=[[*map(float,p/np.linalg.norm(p)),1]])))
    for i in range(11):
        t = i-(lag if i>=6 else 0.)
        x = (t-6.)*40.+(amount if i>=6 else 0.)
        events.append((i+.6,1,dict(release=i+.6,api=i,sample=None if missing else t,
                                  point=[x,1000.,40.],velocity=[40.,0.,0.])))
    for _,_,event in sorted(events):
        yield event


def replay(reader,events):
    for event in events:
        if 'arrival' in event:
            reader.frame(**event)
        else:
            reader.report(**event)
    return reader.first


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',type=float,help='signed step in metres, otherwise read JSONL on stdin')
    p.add_argument('--lag',type=float,default=2.8)
    p.add_argument('--missing',action='store_true')
    p.add_argument('--profile',choices=model.SOURCES,default='ms50')
    p.add_argument('--method',choices=model.METHODS,default='agreement')
    p.add_argument('--budget',choices=model.BUDGETS,default=model.BUDGETS[0])
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    r = Reader(json.loads(a.model.read_text()),a.profile,a.method,a.budget)
    events = demo(a.demo,a.lag,a.missing) if a.demo is not None else map(json.loads,sys.stdin)
    print(json.dumps(dict(first=replay(r,events)),allow_nan=False))
