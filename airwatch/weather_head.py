"""Matched repaint and scale training for the appearance-isolated outline classifier."""
import argparse
from hashlib import sha256
import json

import cv2
import numpy as np

from .paint import repaint
from .refine import patch
from .shape import Shape, descriptor
from .weather_data import ROOT,TRAIN,load
from .weather_train import augment_planes
from .shape_train import train


def cache(path,data,segment,seed,plain=False,*,polarity=False):
    rng = np.random.default_rng(seed)
    masker = Shape(segment,classifier=None,crop_mode='polarity' if polarity else 'native')
    groups = []
    for n,raw in enumerate(data['raw']):
        mask = data['mask'][n]
        center = rng.normal(0,[2.,1.5])+[95.5,55.5]
        width = 64*np.exp(rng.uniform(-.14,.17))
        vectors = np.zeros((8,1344),'f')
        for k in range(8):
            if k==7:
                binary = mask[0]>rng.integers(55,145)
            else:
                im = raw if k<2 or plain else augment_planes(rng,raw,mask,'random')
                x,y = center
                w = width
                if k==0:
                    x,y,w = 95.5,55.5,64.
                elif k==1 or plain:
                    x,y = rng.normal(0,[2.4,1.6])+[95.5,55.5]
                    w = 64*np.exp(rng.uniform(-.16,.18))
                a,b = (patch(plane,x,y,w) for plane in im)
                binary = masker.segment(a,b)
            vec = descriptor(binary)
            if vec is not None:
                vectors[k] = vec
        groups.append(vectors)
        if n%500==0:
            print('Grouped masks',n,len(data['y']),flush=True)
    tmp = path.with_suffix('.pending.npz')
    np.savez(tmp,x=np.stack(groups),y=data['y'],clips=np.unique(data['clip']))
    tmp.replace(path)


def fit(name,segment,seed,epochs,consistency,twin_weight,width,plain,groups,hard_fraction=0.):
    if not set(groups)<=set(TRAIN):
        raise ValueError('reserved or unknown training data')
    cv2.setNumThreads(1)
    folder = ROOT/name
    folder.mkdir(exist_ok=True,parents=True)
    recipe = dict(segment=sha256(segment.read_bytes()).hexdigest(),groups=list(groups),
                  plain=plain,mask_seed=2703,version=1)
    key = sha256(json.dumps(recipe,sort_keys=True).encode()).hexdigest()[:16]
    features = ROOT/('groups_'+key+'.npz')
    if not features.exists():
        cache(features,load(groups),segment,2703,plain)
    meta = dict(**recipe,cache=features.name,seed=seed,epochs=epochs,consistency=consistency,
                twin_weight=twin_weight,width=width)
    if hard_fraction:
        meta.update(hard_fraction=hard_fraction)
    (folder/'head.json').write_text(json.dumps(meta,indent=2))
    dst = folder/'outline.pending'
    train(True,epochs,inputs_path=features,output_path=dst,seed=seed,
          consistency=consistency,twin_weight=twin_weight,width=width,hard_fraction=hard_fraction)
    dst.replace(folder/'outline.onnx')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('segment')
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--epochs',type=int,default=20)
    p.add_argument('--consistency',type=float,default=2.)
    p.add_argument('--twin-weight',type=float,default=1.)
    p.add_argument('--hard-fraction',type=float,default=0.)
    p.add_argument('--width',type=int,choices=[1,2],default=1)
    p.add_argument('--plain',action='store_true')
    p.add_argument('--groups',choices=TRAIN,nargs='+',default=TRAIN)
    a = p.parse_args()
    if not a.name.isidentifier() or not a.segment.isidentifier() or a.epochs<1:
        p.error('invalid experiment')
    if not 0<=a.hard_fraction<=1 or (a.hard_fraction and (a.twin_weight!=1. or a.plain)):
        p.error('hard-view comparisons require uniform class weights and paired training')
    fit(a.name,ROOT/a.segment/'mask.onnx',a.seed,a.epochs,a.consistency,
        a.twin_weight,a.width,a.plain,a.groups,a.hard_fraction)
