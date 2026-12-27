"""Compare a 1 Hz payload at its estimated position epoch with delivered camera rays."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch_trials as study
from . import bridge_delay as previous

MODEL = previous.MODEL.with_name('image_epoch.json')
SOURCES = ('ideal','ms20','ms50','ms100','ms200','ms500','coarse',
           'loss','bias','jump','pulse','api')
METHODS = ('ray','motion','agreement','blend','persistent')
BUDGETS = ('one_per_thousand','five_per_thousand')
SIGNS = (0.,1.,-1.)
MAX_OFFSET = .067
ARM = ('control','forward','backward')


def measurement(r,source):
    """Simulate a measurement channel. Its availability on real hardware is unknown."""
    if source not in SOURCES:
        raise ValueError('unknown sample clock')
    pulse,actual,z,phase,bias,jump,loss = r[:,8:15].T
    if source=='ideal':
        return actual.copy(),0.
    if source in ('pulse','api'):
        return (pulse.copy() if source=='pulse' else r[:,1].copy()),.05
    sigma = float(source[2:])/1000. if source.startswith('ms') else .05
    tick = .25 if source=='coarse' else .01
    nominal = actual+sigma*z
    if source=='bias':
        nominal += bias
    if source=='jump':
        nominal += jump
    sample = (np.round(nominal/tick+phase)-phase)*tick
    if source=='loss':
        sample = np.where(loss,np.nan,sample)
    return sample,float(np.hypot(sigma,tick/np.sqrt(12.)))


def nearest(camera,lengths,clip,epoch,release):
    """Search delivered exposures within the same clip, ties favoring earlier frames."""
    if (len(lengths)==0 or (lengths<=0).any() or lengths.sum()!=len(camera)
            or (clip<0).any() or (clip>=len(lengths)).any() or len(release)!=len(clip)
            or not np.isfinite(release).all()):
        raise ValueError('invalid camera grouping')
    t,arrival = camera[:,:2].T
    if not np.isfinite(camera[:,:2]).all() or (arrival<t).any():
        raise ValueError('invalid camera timing')
    base = 32.*np.repeat(np.arange(len(lengths)),lengths)
    if (np.diff(t+base)<=0.).any() or (t<0.).any() or (t>20.).any():
        raise ValueError('expected ordered, local exposures in short clips')
    ends = np.cumsum(lengths,dtype=np.int64)[clip]
    starts = ends-lengths[clip]
    valid = np.isfinite(epoch)&(epoch<=release)
    safe = np.where(valid,epoch,0.)
    left = np.maximum(starts,np.searchsorted(t+base,safe+32.*clip-MAX_OFFSET))
    right = np.minimum(ends,np.searchsorted(t+base,safe+32.*clip+MAX_OFFSET,side='right'))
    best = starts.copy()
    distance = np.full(len(clip),np.inf)
    for k in range(int((right-left).max(initial=0))):
        j = np.minimum(left+k,ends-1)
        d = np.abs(t[j]-safe)
        use = (left+k<right)&(arrival[j]<=release)&(d<distance-1.e-10)
        best[use] = j[use]
        distance[use] = d[use]
    return best,valid&(distance<=MAX_OFFSET+1.e-10)


def dot(x,y):
    return (x*y).sum(-1)


def norm(x):
    return np.linalg.norm(x,axis=-1)


def link(point,velocity,sample,exposure,objects,available,uncertainty,*,floor=.15):
    """Rank candidate bearings by transverse distance. Track keys only check continuity."""
    if not .02<=floor<=1.:
        raise ValueError('invalid minimum projected fraction')
    speed = norm(velocity)
    dt = np.where(available,exposure-sample,0.)
    location = point+dt[:,None]*velocity
    axes = objects[:,:,:3]
    along = dot(location[:,None],axes)
    gap = norm(location[:,None]-along[:,:,None]*axes)
    gap = np.where((objects[:,:,3]>0.)&(along>0.),gap,np.inf)
    j = np.argmin(gap,axis=1)
    span = np.sort(gap,axis=1)
    a = np.arange(len(point))
    ray = axes[a,j]
    unit = velocity/np.maximum(speed,.01)[:,None]
    projected = unit-dot(unit,ray)[:,None]*ray
    lever = norm(projected)
    ok = (available&(speed>=8.)&(speed<=90.)&(span[:,0]<200.)
          &(span[:,0]+8.<span[:,1])&(lever>=floor))
    delta = dot(location,projected)/np.maximum(lever**2,floor**2)
    noise = np.hypot(3.,.00035*norm(location))/np.maximum(lever,floor)
    scale = np.hypot(noise,speed*uncertainty)
    return dict(valid=ok,ray=delta,scale=scale,lever=lever,slot=j,
                track=objects[a,j,3],speed=speed,unit=unit)


def compare(row,sample,exposure,objects,available,index,uncertainty,*,floor=.15):
    """No sample truth, identities, true ages or position labels enter this routine."""
    p,v = row[:,2:5],row[:,5:8]
    a = link(p,v,sample,exposure,objects,available,uncertainty,floor=floor)
    prev = np.maximum(0,np.arange(len(row))-1)
    dt = np.where(available,sample,0.)
    gap = dt-dt[prev]
    distance = row[:,1]-row[prev,1]
    mean = .5*(v+v[prev])
    axis = mean/np.maximum(.01,norm(mean))[:,None]
    step = dot(p-p[prev]-gap[:,None]*mean,axis)
    paired = (a['valid']&a['valid'][prev]&(a['track']==a['track'][prev])
              &(index==index[prev])&(distance>=.25)&(distance<=4.5)
              &(abs(gap)<=6.)&(dot(a['unit'],a['unit'][prev])>.94))
    s1 = a['scale']
    s2 = np.hypot(np.hypot(4.25,1.8*gap),np.sqrt(2.)*norm(mean)*uncertainty)
    a['step_scale'] = s2
    ray = a['ray']
    ray_score = np.sign(ray)*np.maximum(0.,np.abs(ray)-10.)/s1
    motion_score = np.sign(step)*np.maximum(0.,np.abs(step)-10.)/s2
    both = np.where(ray_score*motion_score>0.,np.sign(ray)*np.minimum(
        np.abs(ray_score),np.abs(motion_score)),0.)
    blend = (ray*s2**2+step*s1**2)/(s1**2+s2**2)
    # Screen only. Do not count the two correlated estimates as independent errors.
    combined = np.where(ray_score*motion_score>0.,.5*(ray_score+motion_score),0.)
    adjacent = np.where((ray_score*ray_score[prev]>0.)&(exposure>exposure[prev]),
                        np.sign(ray)*np.minimum(abs(ray_score),abs(ray_score[prev])),0.)
    screens = dict(ray=(a['valid'],ray_score,ray),motion=(paired,motion_score,step),
                   agreement=(paired,both,blend),blend=(paired,combined,blend),
                   persistent=(paired,adjacent,ray))
    return a,screens


def batch(ds,source,arms=SIGNS,*,assumed=None,floor=.15):
    lengths,ns,frames,r = ds
    index = np.repeat(np.arange(len(ns)),ns)
    clip = index//len(study.CASES)
    sample,uncertainty = measurement(r,source)
    if assumed is not None:
        uncertainty = assumed
    j,available = nearest(frames,lengths,clip,sample,r[:,0])
    exposure = frames[j,0]
    objects = frames[j,2:].reshape(-1,study.SLOTS,5)
    for sign in arms:
        row = r[:,:8].copy()
        row[:,2:5] += sign*r[:,16:19]
        a,screens = compare(row,sample,exposure,objects[:,:,:4],available,index,uncertainty,floor=floor)
        verified = objects[np.arange(len(r)),a['slot'],4]>0.
        yield index,a,screens,verified,sign*r[:,15]


def calibrate(ds,source,*,floor=.15):
    _,ns,_,_ = ds
    index,_,screens,_,_ = next(batch(ds,source,(0.,),floor=floor))
    cuts = {}
    for name,(ok,z,_) in screens.items():
        v = np.zeros(len(ns))
        np.maximum.at(v,index,np.where(ok,abs(z),0.))
        cuts[name] = {key:previous.cut(v,*previous.BUDGETS[key]) for key in BUDGETS}
    return cuts


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unknown image epoch study')
    for s in SOURCES:
        for m in METHODS:
            a,b = (spec['cuts'][s][m][key] for key in BUDGETS)
            if not (np.isfinite(a) and a>=b>=0.):
                raise ValueError('invalid image thresholds')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    data = study.data(a.root,'cal')
    spec = validate(dict(version=1,cuts={s:calibrate(data,s) for s in SOURCES}))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
