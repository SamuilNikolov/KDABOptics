"""Sensitivity to camera geometry conditional on fixed stereo correspondences."""
import argparse
from collections import defaultdict
from copy import copy
import csv
import json
from pathlib import Path

import numpy as np

from optics import Lens
from .optical_span_trials import select_motion,px,replay,sequential
from .stereo_stream import causal

LEVELS=dict(nominal=(0.,),yaw_deg=(-.1,-.02,.02,.1),pitch_deg=(-.1,.1),
            zoom_pct=(-5.,-1.,1.,5.),spacing_m=(-1.,1.),origin_m=(-5.,5.))


def perturb(a,b,axis,case,value,*,factor=1.):
    """Keep the recorded pixels. Change the assumed calibration only."""
    if case not in LEVELS or value not in LEVELS[case] or not 0.<factor<=1.:
        raise ValueError('unknown perturbation')
    value*=factor
    a,b=copy(a),copy(b)
    if case in ('yaw_deg','pitch_deg'):
        u=np.deg2rad(value)
        c,s=np.cos(u),np.sin(u)
        if case=='yaw_deg':
            b.R=b.R@np.array([[c,-s,0.],[s,c,0.],[0.,0.,1.]])
        else:
            b.R=np.array([[c,0.,s],[0.,1.,0.],[-s,0.,c]])@b.R
    if case=='spacing_m':
        d=b.eye-a.eye
        if np.linalg.norm(d)<=abs(value):
            raise ValueError('insufficient baseline')
        b.eye=b.eye+value*d/np.linalg.norm(d)
    if case=='origin_m':
        a.eye=a.eye+value*axis
        b.eye=b.eye+value*axis
    if case=='zoom_pct':
        lens=Lens(None,dict(b.spec,focal_px=b.f*(1.+value/100.)))
        lens.eye,lens.R=b.eye,b.R
        b=lens
    return a,b


def reconstruct(a,b,uv):
    u,left=a.rays(uv[0])
    v,right=b.rays(uv[1])
    sol=px.pair.intersect(a.eye,u,b.eye,v)
    return sol.midpoint,sol.valid&left&right


def prepare(base):
    """Freeze correspondences and scoring epochs before any perturbation."""
    if not (base/'complete').is_file():
        raise ValueError('incomplete capture')
    shot=base.name.split('_')[0]
    mode='live' if (base/'live.json').is_file() else 'sequential'
    if mode=='live':
        group,traces=replay(json.loads((base/'live.json').read_text()))
    else:
        group,traces=sequential(base)
    key,end=select_motion(traces)
    if key is None:
        return
    matches=group.tracks[key].matches
    times=np.array([s/30. for s,_,_ in matches])
    uv=np.array([[r[1+i]['anchor_px'] for r in matches] for i in (0,1)])
    fleet,start,actor,pos,_=px.reference(shot)
    axis=px.pair.basis()[0]
    good=np.ones(len(times),bool)
    for i,lens in enumerate(group.lenses):
        good&=px.proximity((lens,[(r[0]/30.,r[1+i]) for r in matches],{}),fleet,start,actor)
    epochs=[]
    for j in range(3,15):
        original=traces[key].get(j*30,{}).get('prediction')
        mask=(j-times>=0.)&(j-times<=2.)
        if j*30<end or original is None or not good[mask].all():
            continue
        center,before,after=pos(start+j+np.array([0.,-.05,.05]))
        epochs.append((j,mask,original,center,(after-before)/.1))
    return mode,group.lenses,axis,(times,uv,epochs)


def score(a,b,axis,observations,*,verify=False):
    times,uv,epochs=observations
    p,ok=reconstruct(a,b,uv)
    for j,mask,original,center,velocity in epochs:
        use=mask&ok
        fit=causal(times[use],p[use],float(j))
        if verify:
            np.testing.assert_allclose(fit,original,atol=1.e-5)
        errors=None
        if fit is not None:
            delta=fit[0]-center
            dv=fit[1]-velocity
            errors=(delta@axis,np.linalg.norm(delta[:2]),delta[2],dv@axis,
                    (fit[0]-original[0])@axis)
        yield errors


def trial(base):
    data=prepare(base)
    if data is None:
        return
    mode,lenses,axis,observations=data
    for case,levels in LEVELS.items():
        for value in levels:
            a,b=perturb(*lenses,axis,case,value)
            for errors in score(a,b,axis,observations,verify=case=='nominal'):
                yield (mode,case,value),errors


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('pairs',type=Path,nargs='+')
    args=parser.parse_args()
    if args.output.exists() or len(set(p.resolve() for p in args.pairs))!=len(args.pairs):
        parser.error('choose a new output and distinct pairs')
    groups=defaultdict(list)
    for base in args.pairs:
        for key,errors in trial(base):
            groups[key].append(errors)
    with args.output.open('x',newline='') as target:
        writer=csv.writer(target,lineterminator='\n')
        writer.writerow(['capture','parameter','value','baseline','retained','outside20',
                         *[f'{name}_abs_p{q}' for name in ('along_m','horizontal_m','up_m',
                          'along_mps','change_m') for q in (50,90)]])
        for key,values in sorted(groups.items()):
            x=np.abs(np.asarray([r for r in values if r is not None],float))
            metrics=(np.percentile(x,[50,90],axis=0).T.ravel().round(3).tolist()
                     if len(x) else ['']*10)
            writer.writerow([*key,len(values),len(x),int((x[:,0]>20.).sum()) if len(x) else 0,
                             *metrics])


if __name__=='__main__':
    main()
