"""Matched development observations by 3D aspect and apparent width, plus fixed-camera geometry."""
import argparse
from collections import Counter,defaultdict
import csv
from itertools import product

import numpy as np

from optics import axes
from .geometry import unit
from .recordings import MODELS,Recording,STORE,evaluation_labels,read
from .score import table
from .seed_stability import FAMILIES,OUTCOMES,completed
from .track_audit import hull
from .weather_data import ROOT,MODES


def aspect_deg(noses,delta):
    """Nose-to-camera angle, including aircraft pitch and camera elevation."""
    a,b = np.asarray(noses,float),np.asarray(delta,float)
    if (a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=3 or not np.isfinite([a,b]).all()
            or np.any(np.linalg.norm(a,axis=1)<1e-8) or np.any(np.linalg.norm(b,axis=1)<1e-8)):
        raise ValueError('invalid direction')
    return np.degrees(np.arccos(np.clip(-(unit(a)*unit(b)).sum(axis=1),-1,1)))


def observations():
    seen = set()
    for phase in MODES:
        for movie in sorted((STORE/('WX_Heavy_'+phase)).glob('*/Live.mp4')):
            path = movie.parent
            actor = read(path/'trial.json')['actor']
            if actor not in MODELS or (actor,phase) in seen:
                raise ValueError('unexpected aircraft')
            seen.add((actor,phase))
            rec = Recording(path)
            lens = rec.lenses[0]
            gt = evaluation_labels(rec,hull=hull(actor))
            if (not np.isfinite(rec.scene).all() or np.any(np.diff(rec.scene)<0)
                    or lens.model!=1 or (lens.w,lens.h)!=(1280,720)):
                raise ValueError('unexpected clock or camera')
            idx = np.flatnonzero(np.r_[True,np.diff(rec.scene)>0] & gt['visible'])
            state = gt['state'][idx]
            delta = state[:,:3]-lens.eye
            rot = np.stack([axes(*a) for a in state[:,3:]])
            vertices = hull(actor)@rot+delta[:,None,:]
            check = projected([fit(vertices,lens.R,'pinhole')],'pinhole',lens.spec['fov'])
            if not np.allclose(check*lens.w,gt['size'][idx,0],atol=.001,rtol=0):
                raise ValueError('native re-projection failed')
            key = path.relative_to(STORE).as_posix()
            yield (key,actor,phase,idx,aspect_deg(rot[:,0],delta),gt['size'][idx,0],
                   gt['distance'][idx],vertices,lens.eye)
    if seen!=set(product(MODELS,MODES)):
        raise ValueError('missing development clip')


def readout(row,actor):
    label = row['prediction']
    if row['found']=='False':
        if label or row['angle'] or row['visual_identified'] or row['visual_correct']:
            raise ValueError('output on missed observation')
        return 'missed',np.nan
    if (row['found']!='True' or (label and label not in MODELS)
            or row['visual_identified']!=str(bool(label)) or row['visual_correct']!=str(label==actor)):
        raise ValueError('inconsistent visual outcome')
    angle = float(row['angle'])
    if not 0<=angle<=180:
        raise ValueError('invalid angle')
    return ('correct' if label==actor else 'wrong' if label else 'abstained'),angle


def load_results(folder,clips,expected):
    lookup = {k.replace('/','_'):v for k,v in clips.items()}
    if len(lookup)!=len(clips):
        raise ValueError('ambiguous names')
    results = defaultdict(list)
    with (folder/'frames.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            actor,phase,idx = lookup[row['clip']]
            items = results[actor,phase]
            if len(items)>=len(idx) or idx[len(items)]!=int(row['frame']):
                raise ValueError('unmatched frame')
            items.append(readout(row,actor))
    for clip,(actor,phase,idx) in clips.items():
        ref = expected[actor,phase]
        actual = Counter(k for k,_ in results[actor,phase])
        if (clip!=ref['clip'] or ref['visible']!=len(idx) or sum(actual.values())!=len(idx)
                or any(ref[k]!=actual[k] for k in OUTCOMES)):
            raise ValueError('incomplete or inconsistent results')
    return [entry for key in clips.values() for entry in results[key[:2]]]


def bins(actors,aspect,width):
    for actor in ('all',*MODELS):
        mask = np.ones(len(actors),bool) if actor=='all' else actors==actor
        yield actor,'all',0,None,mask
        for field,values,edges in [('nose_deg',aspect,[0,8,10,12,15]),('width_px',width,[0,100,120,160,200])]:
            for lo,hi in zip(edges,edges[1:]+[None]):
                subset = mask & (values>=lo)
                if hi is not None:
                    subset &= values<hi
                if subset.any():
                    yield actor,field,lo,hi,subset


def recognition(clips,geometry,seeds):
    runs = completed(ROOT,FAMILIES)
    if len(set(seeds))!=len(seeds) or len(seeds)<2 or any(not set(seeds)<=r.keys() for r in runs.values()):
        raise ValueError('use distinct completed seeds across all six families')
    actors,aspect,width,distance,phase = map(np.concatenate,zip(*geometry))
    partitions = list(bins(actors,aspect,width))
    for actor in ('DA42','DA62'):
        for mode in MODES:
            for label,field,lo,hi,mask in list(partitions):
                if label==actor and field=='nose_deg':
                    subset = mask & (phase==mode)
                    if subset.any():
                        partitions.append((actor,mode+'_nose_deg',lo,hi,subset))
    for family in FAMILIES:
        outcomes,errors = [],[]
        for seed in seeds:
            data = load_results(ROOT/f'LiveRate{family}{seed}',clips,runs[family][seed])
            states,angles = zip(*data)
            outcomes.append(states)
            errors.append(angles)
        y,e = np.array(outcomes),np.array(errors)
        for actor,variable,lo,hi,mask in partitions:
            subset = y[:,mask]
            angles = e[:,mask]
            angles = angles[np.isfinite(angles)]
            counts = {k:int((subset==k).sum()) for k in OUTCOMES}
            rates = (subset=='correct').mean(axis=1)
            yield dict(family=family,actor=actor,variable=variable,lo=lo,hi=hi,
                       seeds=' '.join(map(str,seeds)),exposures=int(mask.sum()),decisions=subset.size,
                       median_range_m=round(float(np.median(distance[mask])),1),
                       median_width_px=round(float(np.median(width[mask])),2),
                       median_aspect_deg=round(float(np.median(aspect[mask])),3),
                       **counts,correct_pct=round(100*rates.mean(),3),min_pct=round(100*rates.min(),3),
                       max_pct=round(100*rates.max(),3),
                       found_deg95=round(float(np.percentile(angles,95)),6) if len(angles) else None)


def fit(vertices,rotation,projection):
    """Projected horizontal bounds in units of focal length, before testing aperture sizes."""
    xyz = vertices@rotation.T
    forward,x,y = np.moveaxis(xyz,-1,0)
    if projection=='pinhole':
        depth = np.maximum(forward,1e-10)
        horizontal,vertical = x/depth,y/depth
        extent = np.maximum(abs(horizontal),abs(vertical)*16/9).max(axis=1)
    elif projection=='equidistant':
        radius = np.hypot(x,y)
        theta = np.arctan2(radius,forward)
        horizontal = x*theta/np.maximum(radius,1e-10)
        extent = theta.max(axis=1)
    else:
        raise ValueError('unknown projection')
    return np.where(forward.min(axis=1)>0,extent,np.inf),np.ptp(horizontal,axis=1)


def projected(bounds,projection,fov):
    """Per-exposure width fraction. Zero if no aperture contains the whole outline."""
    if (projection not in ('pinhole','equidistant') or not bounds or not 0<fov<=180
            or (projection=='pinhole' and fov==180)):
        raise ValueError('invalid projection, field or empty rig')
    half = np.deg2rad(fov/2)
    limit = np.tan(half) if projection=='pinhole' else half
    return np.maximum.reduce([np.where(e<=limit,w/(2*limit),0.) for e,w in bounds])


MOUNTS = {'07R':(233.33,), '07L':(253.49,), 'pair':(233.33,253.49), 'middle':(243.41,)}
OFFSETS = [(0,0,0),(-2,0,0),(2,0,0),(0,-1,0),(0,1,0),(0,0,5)]


def views(vertices):
    for projection,fields in [('pinhole',(5,8,10,12,14,15,20,35,65)),('equidistant',(180,))]:
        for yaw,pitch,roll in OFFSETS:
            bounds = {a:fit(vertices,axes(a+yaw,pitch,roll),projection) for a in (233.33,253.49,243.41)}
            for mount,azimuths in MOUNTS.items():
                for fov in fields:
                    yield (projection,mount,yaw,pitch,roll,fov),projected([bounds[a] for a in azimuths],projection,fov)


def coverage(samples):
    for (projection,mount,yaw,pitch,roll,fov),parts in samples.items():
        for actor in ('all','diamonds',*MODELS):
            frac = np.concatenate([x for a,x in parts if actor=='all' or actor==a
                                   or (actor=='diamonds' and a in ('DA42','DA62'))])
            for width in (1280,1920,3840):
                px = frac*width
                found = px>0
                yield dict(projection=projection,mount=mount,yaw_offset=yaw,pitch=pitch,roll=roll,
                           hfov=fov,width=width,height=width*9//16 if projection=='pinhole' else width,
                           actor=actor,exposures=len(px),inside=int(found.sum()),
                           ge60=int((px>=60).sum()),ge120=int((px>=120).sum()),ge180=int((px>=180).sum()),
                           median_inside_px=round(float(np.median(px[found])),2) if found.any() else None)


def run(name,seeds):
    if not name.isidentifier() or (ROOT/name).exists():
        raise ValueError('use a new local report name')
    clips,geometry,samples = {},[],defaultdict(list)
    eye = None
    for key,actor,phase,idx,aspect,width,distance,vertices,origin in observations():
        if eye is None:
            eye = origin
        if not np.allclose(eye,origin,rtol=0,atol=1e-5):
            raise ValueError('different mount origins')
        clips[key] = actor,phase,idx
        geometry.append((np.repeat(actor,len(idx)),aspect,width,distance,np.repeat(phase,len(idx))))
        for case,frac in views(vertices):
            samples[case].append((actor,frac))
    scores = list(recognition(clips,geometry,seeds))
    cameras = list(coverage(samples))
    folder = ROOT/name
    folder.mkdir(exist_ok=False)
    table(folder/'recognition.csv',scores)
    table(folder/'geometry.csv',cameras)
    print(len(clips),'clips',sum(len(v[2]) for v in clips.values()),'exposures',
          len(scores),'measured strata',len(cameras),'geometric estimates')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seeds',nargs='+',type=int,required=True)
    a = p.parse_args()
    run(a.name,a.seeds)
