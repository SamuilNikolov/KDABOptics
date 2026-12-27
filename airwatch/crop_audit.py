"""Classifier-only diagnostic on manually centered targets. Never a detector score."""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

from .footage import timestamps
from .footage_score import LABELS
from .images import Sweep,extract
from .infer import Network
from .recordings import MODELS
from .reserve_protocol import ROOT,NETWORKS


def crops(video,labels,prepare=None):
    ts = timestamps(video)
    source = cv2.VideoCapture(str(video))
    sweep = Sweep()
    wanted = {i:row for i,row in labels.items() if row[0]!='partial'}
    try:
        for i,t in enumerate(ts):
            if not source.grab():
                raise ValueError('premature end')
            if i%3:
                continue
            ok,image = source.retrieve()
            if not ok:
                raise ValueError('undecodable frame')
            planes = sweep.update(image,t)
            if i not in wanted:
                continue
            if planes is None:
                raise ValueError('need history for annotated frame')
            group,target,(l,u,r,b) = wanted.pop(i)
            if not (0<=l<r<=image.shape[1] and 0<=u<b<=image.shape[0]):
                raise ValueError('annotation outside frame')
            x,y,w = (l+r)/2,(u+b)/2,r-l
            if prepare is None:
                patches = [extract(planes,x,y,w*factor) for factor in (.90,1.,1.12)]
                yield group,target,np.stack(patches)
            else:
                yield group,target,prepare(planes,x,y,w)
        if source.grab() or wanted:
            raise ValueError('incomplete timestamp alignment')
    finally:
        source.release()


def probabilities(logits):
    if logits.ndim!=2 or logits.shape[1]<6 or not np.isfinite(logits[:,:6]).all():
        raise ValueError('invalid class output')
    x = logits[:,:6].astype(float)
    p = np.exp(x-x.max(axis=1,keepdims=True))
    return p/p.sum(axis=1,keepdims=True)


def labels(p):
    if p.shape!=(3,6):
        raise ValueError('expected three crop scales')
    index = int(p[1].argmax())
    if not index:
        return dict(top=None,strict=None,consistent=None)
    name = MODELS[index-1]
    strict = p[1,index]>=.9
    agree = strict and (p.argmax(axis=1)==index).all() and p[:,index].min()>=.7
    return dict(top=name,strict=name if strict else None,consistent=name if agree else None)


def evaluate(samples,nets):
    result = {}
    for group,target,patches in samples:
        for name,net in nets.items():
            decisions = labels(probabilities(net(patches)))
            for rule,pred in decisions.items():
                counts = result.setdefault((group,target,name,rule),Counter())
                counts['frames'] += 1
                counts['abstain' if pred is None else 'correct' if pred==target else 'wrong'] += 1
                if pred:
                    counts[pred] += 1
    return [dict(group=g,target=t,model=m,rule=r,**counts)
            for (g,t,m,r),counts in sorted(result.items())]


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='Directory of original WebM files by alias')
    parser.add_argument('--robust',action='store_true',help='Also score the local Robust811 detail network')
    a = parser.parse_args()
    cv2.setNumThreads(1)
    nets = dict(bundled=Network())
    if a.robust:
        nets['robust'] = Network(ROOT/NETWORKS[0])
    for clip,truth in LABELS.items():
        samples = crops(a.folder/(clip+'.webm'),truth)
        print(json.dumps(dict(clip=clip,metrics=evaluate(samples,nets))),flush=True)
