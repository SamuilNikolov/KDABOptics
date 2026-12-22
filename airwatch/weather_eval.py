"""Predeclared development metrics. The reserved pair gets full-video scoring only."""
import argparse
from collections import deque

import cv2
import numpy as np

from .paint import repaint
from .shape import Shape,BUNDLE
from .score import table
from .weather_data import ROOT, VALIDATION, load
from .recordings import MODELS

SCENARIOS = ('original','red_luma','white_tail','dark_tail','mid_tail','flat','stripe','low_contrast')


def alter(x,mask,scenario):
    if scenario not in ('stripe','low_contrast'):
        return repaint(x,mask,scenario)
    g,d = x.astype('f')
    if scenario=='stripe':
        y,z = np.indices(g.shape)
        paint = np.where((y*3+z)%17>7,32.,215.)
        delta = (paint-g)*mask[0]/255
        return (g+delta).clip(0,255),np.abs(d+delta).clip(0,255)
    return g*.45+68,d*.45


def compare(segment,head,folder):
    cv2.setNumThreads(1)
    net = Shape(segment,head)
    data = load(VALIDATION)
    folder.mkdir(exist_ok=True,parents=True)
    variants = {}
    rows = []
    for scenario in SCENARIOS:
        pred = []
        dice = []
        for raw,m in zip(data['raw'],data['mask']):
            a,b = alter(raw[:,28:84,48:144],m,scenario)
            mask,prob = net.predict(a,b)
            pred.append(prob if prob is not None else np.zeros(5))
            gt = m[0]>90
            dice.append(2*(gt & mask).sum()/max(1,gt.sum()+mask.sum()))
        variants[scenario] = np.asarray(pred)
        print(scenario,'foreground dice',np.mean(dice).round(3),flush=True)
        for window in (0.,.6,1.2,2.4):
            top = temporal(variants[scenario],data,window)
            base = temporal(variants['original'],data,window)
            for threshold,margin in ((0.,0.),(.39,.18),(.65,.32),(.8,.45)):
                now = select(top,threshold,margin)
                ref = select(base,threshold,margin)
                for label in range(-1,5):
                    use = np.ones(len(now),bool) if label<0 else data['y']==label
                    common = use&(now>=0)&(ref>=0)
                    rows.append(dict(scenario=scenario,window_s=window,threshold=threshold,margin=margin,
                        actor='all' if label<0 else MODELS[label],n=int(use.sum()),
                        correct=int((use&(now==data['y'])).sum()),accepted=int((use&(now>=0)).sum()),
                        coverage_changes=int((use&((now>=0)!=(ref>=0))).sum()),
                        paired=int(common.sum()),switches=int((common&(now!=ref)).sum()),
                        dice=float(np.mean(np.asarray(dice)[use])),
                        confusion=' '.join(map(str,np.bincount(now[use]+1,minlength=6)))))
    table(folder/'stress.csv',rows)
    np.savez(folder/'decisions.npz',**variants,y=data['y'],t=data['t'],clip=data['clip'])


def temporal(pred,data,window):
    if window==0:
        return pred
    out = np.zeros_like(pred)
    q = deque()
    last = None
    for i,(t,key,scores) in enumerate(zip(data['t'],data['clip'],pred)):
        if key!=last or (q and (t<=q[-1][0] or t-q[-1][0]>.45)):
            q.clear()
        last = key
        while q and q[0][0]<=t-window:
            q.popleft()
        if not scores.any():
            continue
        q.append((t,scores))
        if len(q)>=4:
            out[i] = np.mean([r for _,r in q],axis=0)
    return out


def select(pred,threshold,margin):
    top = np.sort(pred,axis=1)
    eligible = (top[:,-1]>0)&(top[:,-1]>=threshold)&((top[:,-1]-top[:,-2])>=margin)
    return np.where(eligible,pred.argmax(1),-1)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--segment')
    p.add_argument('--head')
    args = p.parse_args()
    if not all(s.isidentifier() for s in (args.name,args.segment or 'bundle',args.head or 'bundle')):
        p.error('expected experiment names')
    compare((ROOT/args.segment if args.segment else BUNDLE)/'mask.onnx',
            (ROOT/args.head if args.head else BUNDLE)/'outline.onnx',ROOT/args.name)
