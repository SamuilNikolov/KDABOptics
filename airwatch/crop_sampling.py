"""Paired sampling ablations on the same manually centered video crops."""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

from .crop_audit import crops,labels,probabilities
from .footage_score import LABELS
from .images import extract
from .infer import Network
from .reserve_protocol import ROOT,NETWORKS


def area_patch(planes,x,y,span):
    """Area filter before reducing the annotated width to the model's 64 pixels."""
    if not np.isfinite([x,y,span]).all() or span<=0:
        raise ValueError('invalid patch')
    if span<=64:
        return extract(planes,x,y,span)
    h,w = planes[0].shape
    size = (max(1,round(w*64/span)),max(1,round(h*64/span)))
    sx,sy = size[0]/w,size[1]/h
    scaled = [cv2.resize(p,size,interpolation=cv2.INTER_AREA) for p in planes]
    return extract(scaled,(x+.5)*sx-.5,(y+.5)*sy-.5,span*sx)


def prepare(planes,x,y,width):
    patches = {}
    for method,sample in [('original',extract),('area',area_patch)]:
        a = np.stack([sample(planes,x,y,width*s) for s in (.90,1.,1.12)])
        patches[method] = a
        intensity = a.copy()
        intensity[:,1] = 0.
        patches[method+'_still'] = intensity
    return patches


def paired(samples,nets):
    result = {}
    for group,target,variants in samples:
        for name,net in nets.items():
            predictions = {key:labels(probabilities(net(patches))) for key,patches in variants.items()}
            for key,candidates in predictions.items():
                for rule,pred in candidates.items():
                    original = predictions['original'][rule]
                    data = result.setdefault((group,target,name,rule,key),Counter())
                    data['frames'] += 1
                    data['abstain' if pred is None else 'correct' if pred==target else 'wrong'] += 1
                    data['gained'] += int(original!=target and pred==target)
                    data['lost'] += int(original==target and pred!=target)
                    data['new_error'] += int(original in (None,target) and pred not in (None,target))
                    data['removed_error'] += int(original not in (None,target) and pred in (None,target))
    return [dict(group=g,target=t,model=m,rule=r,method=k,**values)
            for (g,t,m,r,k),values in sorted(result.items())]


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--robust',action='store_true')
    a = p.parse_args()
    cv2.setNumThreads(1)
    nets = dict(bundled=Network())
    if a.robust:
        nets['robust'] = Network(ROOT/NETWORKS[0])
    for clip,truth in LABELS.items():
        samples = crops(a.folder/(clip+'.webm'),truth,prepare)
        print(json.dumps(dict(clip=clip,metrics=paired(samples,nets))),flush=True)
