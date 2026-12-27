"""Single-primary transfer probe. Outputs are research scores, never aircraft identity."""
from collections import deque
from dataclasses import dataclass,field

import numpy as np

from .footage_score import iou
from .recordings import MODELS
from .refine import patch
from .shape import blend


def silhouette_scores(pair,planes,box,ratio=1.,still=False):
    l,t,r,b = box
    args = ((l+r)/2,(t+b)/2,(r-l)*ratio)
    g = patch(planes[0],*args)
    d = np.zeros_like(g) if still else patch(planes[1],*args)
    a,b = [head.predict(g,d)[1] for head in pair]
    return blend(a,b,.5)


def winner(scores,strict=True):
    if scores is None:
        return None
    top = int(np.argmax(scores))
    if strict and (scores[top]<.60 or scores[top]-np.partition(scores,-2)[-2]<.18):
        return None
    return MODELS[top]


@dataclass
class Vote:
    """Clear on a missing box or discontinuity. Never fill a missing mask."""
    history: deque = field(default_factory=deque)
    last: float | None = None
    previous: list | None = None

    def step(self,t,box,scores):
        if not np.isfinite(t) or self.last is not None and t<=self.last:
            raise ValueError('presentation times must advance')
        if (box is None or self.previous is None or t-self.last>.35 or
                iou(box,self.previous)<.35):
            self.history.clear()
        self.last,self.previous = t,box
        while self.history and t-self.history[0][0]>1.2:
            self.history.popleft()
        if box is None or scores is None:
            return None
        if (np.shape(scores)!=(len(MODELS),) or not np.isfinite(scores).all() or
                min(scores)<0 or not np.isclose(sum(scores),1.)):
            raise ValueError('expected finite class scores summing to one')
        self.history.append((t,scores))
        if len(self.history)<4:
            return None
        votes = np.stack([v for _,v in self.history])
        label = winner(votes.mean(axis=0))
        if label is not None and np.mean(votes.argmax(axis=1)==MODELS.index(label))>=.75:
            return label
        return None


class Probe:
    def __init__(self,pair):
        self.pair = pair
        self.methods = {m:Vote() for m in ('vote','still','scales')}

    def step(self,t,planes,proposal):
        box = proposal['box']
        primary = still = scales = None
        if box is not None and planes is not None:
            primary = silhouette_scores(self.pair,planes,box)
            still = silhouette_scores(self.pair,planes,box,still=True)
            crops = [primary]+[silhouette_scores(self.pair,planes,box,w) for w in (.9,1.1)]
            good = [p for p in crops if p is not None]
            if len(good)>=2:
                scales = np.mean(good,axis=0)
        predictions = dict(join=proposal['prediction'],forced=winner(primary,False),
                           single=winner(primary))
        for key,scores in zip(self.methods,(primary,still,scales),strict=True):
            predictions[key] = self.methods[key].step(t,box,scores)
        return predictions
