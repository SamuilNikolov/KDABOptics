"""Causal appearance plus cross-lens motion corroboration on a stationary rig.
Inputs are images in sensor order and realized calibration. No reports, truth
IDs, terrain, trajectory or reference images. Pairing displaced lenses requires compact mount mode.
"""
import numpy as np
from scipy.optimize import linear_sum_assignment
from proposals import ImageTracker

def pairs(observations,lenses,compact=False):
    """One-to-one angular support across each pair. Return observed camera IDs."""
    support=[set() for _ in observations]
    channels=[]
    for i,lens in enumerate(lenses):
        indices=[k for k,v in enumerate(observations) if v['camera']==i and v['hits']>=2]
        if not indices:continue
        rays,valid=lens.rays([observations[k]['center'] for k in indices])
        if not valid.any():continue
        indices=np.asarray(indices)[valid]
        spans=np.array([observations[k]['bbox'] for k in indices])
        width=np.max(spans[:,2:]-spans[:,:2],axis=1)
        # At most half a degree even for very extended or low-resolution blobs.
        tol=np.minimum(np.deg2rad(.5),(1.8+.18*width)/lens.f)
        for other,j,prior,unit,t in channels:
            delta=lens.eye-other.eye
            distance=np.linalg.norm(delta)
            if distance<=.001:
                chord=np.linalg.norm(rays[valid,None]-unit[None],axis=2)
            elif compact and distance<=.500001:
                from parallax import chord as residual
                chord=residual(rays[valid],unit,delta)
            else:continue
            cost=chord/np.maximum(t[None],tol[:,None])
            cost[cost>1]=1.e6
            for a,b in zip(*linear_sum_assignment(cost)):
                if cost[a,b]>1:continue
                support[indices[a]].add(j)
                support[prior[b]].add(i)
        channels.append((lens,i,indices,rays[valid],tol))
    return support

class Corroborated(ImageTracker):
    def __init__(self,model,lenses):
        if len(lenses)!=6 or model is None:raise ValueError('six calibrated channels and classifier required')
        super().__init__(model,adaptive=True)
        self.propose.detector.threshold=2
        self.lenses=lenses
        self.warmup=7

    def step(self,bgr):
        hits,patches=self.propose(bgr)
        scores=self.model(patches)
        self.tracker.step(self.i,hits)
        self.i+=1
        out=[]
        for q,score,partners in zip(hits,scores,pairs(hits,self.lenses),strict=True):
            if score<self.threshold and not partners:continue
            out.append(dict(q,score=score,support=sorted(partners),
                            route='network' if score>=self.threshold else 'paired_motion'))
        return out
