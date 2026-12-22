"""Counterfactual end-to-end paint replay. No positions or masks enter the analyzer."""
import argparse

import cv2
import numpy as np

from .infer import Network
from .images import SWEEPS
from .shape import CROP_MODES
from .masks import masks
from .recordings import STORE, Recording, evaluation_labels, read
from .run import Analyzer
from .score import table
from .weather_data import ROOT, TRAIN, VALIDATION

VARIANTS = ('original','red','blue','white','stripe','neutral')


def repaint(gray,coverage,center,width,variant):
    """Luminance tests on local sensor data, before motion detection.

    Tail mask approximates upper rear-facing surfaces with depth-tested triangles.
    Preserve some local shading. Do not use these changes as physical radiance truth.
    """
    if variant=='original':
        return gray
    dst = gray.copy()
    x,y = center
    h,w = gray.shape
    u,v = max(0,int(x-.78*width)),max(0,int(y-.47*width))
    r,b = min(w,int(x+.78*width)+1),min(h,int(y+.47*width)+1)
    roi = gray[v:b,u:r]
    if roi.size==0:
        return dst
    body = variant in ('neutral','stripe')
    s = 64/width
    transform = np.array([[s,0,47.5+(u-x)*s],[0,s,27.5+(v-y)*s]],'f')
    alpha = cv2.warpAffine(coverage[0 if body else 1],transform,(r-u,b-v),
                           flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP).astype('f')/255
    if variant=='stripe':
        yy,xx = np.indices(roi.shape)
        value = np.where(((yy+v-y)*s+.08*(xx+u-x)*s)%6<2,40,200)
    else:
        value = {'red':76,'blue':29,'white':235,'neutral':160}[variant]
    dst[v:b,u:r] = np.rint(roi+.83*alpha*(value-roi.astype('f'))).clip(0,255).astype('u1')
    return dst


def measure(clip,net,opts):
    if read(clip.parent/'request.json')['offline'] is not True:
        raise ValueError('local development clips only')
    rec = Recording(clip)
    gt = evaluation_labels(rec)
    name = gt['model']
    # Each counterfactual owns its own temporal buffers and association state.
    engines = {k:Analyzer(rec.lenses,net,None,'silhouette',False,opts.segment,opts.outline,
                          opts.sweep,opts.crop_mode,opts.history) for k in VARIANTS}
    data = {key:[] for key in engines}
    last = -np.inf
    for i,frame in rec.frames(opts.stride):
        t = rec.scene[i]
        if t<=last:
            continue
        last = t
        center,width = gt['center'][i],gt['size'][i,0]
        shade = masks(name,rec.lenses[0],gt['state'][i],center,width)
        gray = cv2.cvtColor(rec.crop(frame),cv2.COLOR_BGR2GRAY)
        for variant,engine in engines.items():
            image = repaint(gray,shade,center,width,variant)
            obs = engine.step({0:image},t)
            if not gt['visible'][i]:
                continue
            dist = [np.linalg.norm(o['center_px']-center)/width for o in obs]
            target = obs[int(np.argmin(dist))] if dist and min(dist)<.25 else None
            data[variant].append((target is not None,target['model'] if target else None))
    base = data['original']
    for variant,series in data.items():
        paired = [(a,b) for (_,a),(_,b) in zip(base,series) if a and b]
        yield dict(group=clip.parent.name,model=name,variant=variant,n=len(series),
                   found=sum(int(f) for f,_ in series),decided=sum(bool(p) for _,p in series),
                   correct=sum(p==name for _,p in series),
                   detection_changes=sum(a!=b for (a,_),(b,_) in zip(base,series)),
                   decision_changes=sum(bool(a)!=bool(b) for (_,a),(_,b) in zip(base,series)),
                   paired=len(paired),switches=sum(a!=b for a,b in paired))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',default='paint_replay')
    p.add_argument('--groups',nargs='+',default=VALIDATION,choices=TRAIN+VALIDATION)
    p.add_argument('--models',nargs='+')
    p.add_argument('--weights')
    p.add_argument('--segment')
    p.add_argument('--outline')
    p.add_argument('--sweep',default='persistent',choices=SWEEPS)
    p.add_argument('--crop-mode',default='native',choices=CROP_MODES)
    p.add_argument('--history',type=float,default=1.2)
    p.add_argument('--stride',type=int,default=3)
    args = p.parse_args()
    if not args.name.isidentifier() or args.stride<1:
        p.error('provide a name and a positive stride')
    cv2.setNumThreads(1)
    folder = ROOT/args.name
    folder.mkdir(exist_ok=True,parents=True)
    net = Network(args.weights)
    rows = []
    for group in args.groups:
        for video in sorted(STORE.glob(group+'_*/*/Live.mp4')):
            if read(video.parent.parent/'state.json')['stage']!='complete':
                raise RuntimeError('unfinished trial')
            if args.models and read(video.parent/'trial.json')['actor'] not in args.models:
                continue
            out = list(measure(video.parent,net,args))
            rows.extend(out)
            print(group,video.parent.name,[(r['correct'],r['switches']) for r in out],flush=True)
            table(folder/'full_paint.csv',rows)
    if not rows:
        raise FileNotFoundError('no matching trials')


if __name__=='__main__':
    main()
