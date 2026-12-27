"""Cross-airport family experiment. No media or embeddings leave the machine."""
import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .airframe_review import Review,crop
from .coco_replay import CPU,Hybrid
from .review_eval import WET,TARGET,proposals,summary,write

# All Portland videos stay together. Still photos are never training examples.
FAMILIES = ('737','A320 family','other')


def group(name):
    if name in WET:
        return 'weather'
    if name in ('pdx','delta','b739'):
        return 'portland'
    if name in ('cve','eko'):
        return 'taxi'
    return name


def subject(name):
    return name if name in FAMILIES[:2] else 'other'


def training_indices(rows,held):
    return [i for i,r in enumerate(rows) if r['located'] and r['clip'] in TARGET
            and group(r['clip'])!=held]


def unit(x):
    x = np.asarray(x,dtype='f')
    if x.ndim!=2 or not np.isfinite(x).all():
        raise ValueError('invalid descriptors')
    return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-8)


def fit(rows,features,held):
    # Center only on reference clips. Give every family equal mass and
    # divide its weight equally among source videos, then their frames.
    idx = training_indices(rows,held)
    names = [rows[i]['clip'] for i in idx]
    counts = Counter(names)
    labels = {n:subject(TARGET[n]) for n in counts}
    videos = Counter(labels.values())
    if set(videos)!=set(FAMILIES):
        raise ValueError('missing reference family')
    x = unit([features[i] for i in idx])
    w = np.array([1./(counts[n]*videos[labels[n]]) for n in names])
    center = np.average(x,axis=0,weights=w)
    train = unit(x-center)
    y = np.array([[float(labels[n]==c) for c in FAMILIES] for n in names])
    alpha = np.linalg.solve(train@train.T+np.diag(.1/w),y-y.mean(axis=1,keepdims=True))
    return center,train.T@alpha


def infer(fit_result,x):
    center,coef = fit_result
    values = (unit(unit([x])-center)@coef)[0]
    first,second = np.argsort(-values)[:2]
    gap = float(values[first]-values[second])
    return FAMILIES[first],gap


class Gradients:
    def __init__(self):
        self.hog = cv2.HOGDescriptor((128,64),(16,16),(8,8),(8,8),9)

    def __call__(self,frame,box):
        patch = crop(frame,box,224,'mono')[56:168,:,0]
        return self.hog.compute(cv2.resize(patch,(128,64),interpolation=cv2.INTER_AREA)).ravel()


def extract(folder,out,model):
    network = Hybrid(CPU(folder/'cpu88.onnx',2))
    hog = Gradients()
    with (out/'samples.jsonl').open('x',encoding='utf8') as f:
        for info,frame,box in proposals(folder,network,[*WET,*TARGET]):
            times = {}
            if box is not None:
                start = perf_counter()
                h = hog(frame,box)
                times['hog'] = (perf_counter()-start)*1e3
                start = perf_counter()
                v = model.descriptor(frame,box)
                times['vit'] = (perf_counter()-start)*1e3
                np.savez(out/(info['clip']+str(info['frame'])+'.npz'),hog=h,vit=v)
            print(json.dumps(dict(**info,times=times)),file=f,flush=True)


def score(out):
    rows = [json.loads(s) for s in (out/'samples.jsonl').read_text().splitlines()]
    for mode in ('hog','vit'):
        features = {}
        for i,r in enumerate(rows):
            if r['box']:
                with np.load(out/(r['clip']+str(r['frame'])+'.npz'),allow_pickle=False) as data:
                    features[i] = data[mode]
        models = {g:fit(rows,features,g) for g in set(group(r['clip']) for r in rows)}
        for i,r in enumerate(rows):
            first,gap = infer(models[group(r['clip'])],features[i]) if r['box'] else ('',0.)
            # Keep 'other' as abstention. Margins in ridge units, not probabilities.
            for limit in (0.,.10,.25):
                yield dict(clip=r['clip'],frame=r['frame'],mode=mode,side=limit,
                           expected=r['expected'],located=r['located'],box=r['box'],top=first,
                           released=first if first!='other' and gap>limit else '',
                           margin=round(gap,5),ms=r['times'].get(mode,''))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    cv2.setNumThreads(1)
    args.out.mkdir(parents=True,exist_ok=False)
    extract(args.folder,args.out,Review(args.folder/'Wet'/'fgvc'))
    checks = list(score(args.out))
    write(args.out/'decisions.csv',checks)
    write(args.out/'summary.csv',(dict(margin=r.pop('side'),**r) for r in summary(checks)))
