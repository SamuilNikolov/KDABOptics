"""Bounded offline clock-transfer study on saved twin rays. No live receiver."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time

import numpy as np

from . import forward_run as base

CASES = ('fresh','new_hidden_age','old_hidden_age','arrival_only','calibration_drift')
SIZES = (10,20,40,80)
METHODS = ('raw','prefix','whole','difference')
FIELDS = ('trials','scored','incorrect_track','sum_abs_m','sum_sq_m','within_10m',
          'flag_20m','right_direction_20m','sum_estimate_m','sum_abs_clock_s')
NAMES = tuple(sorted(base.clips('train')))+base.VIEWS
OFFSETS = np.arange(-120,121,dtype=float)*.01


def primary(frames,labels,actor):
    # Freeze one local optical track using the initial camera samples only.
    origin = frames[0]['t']
    counts = Counter(row['track'] for frame in frames if frame['t']-origin<7.
                     for row in frame['observations'])
    if not counts:
        return None
    key = counts.most_common(1)[0][0]
    pairs = [(frame['t']-origin,row['ray_enu'],target==actor)
             for frame,truth in zip(frames,labels,strict=True)
             for row,target in zip(frame['observations'],truth,strict=True) if row['track']==key]
    if len(pairs)<8:
        return None
    t,rays,valid = map(np.asarray,zip(*pairs))
    if np.any(np.diff(t)<=0):
        return None
    return t,rays,valid


def grid(vision,t,point,eye,velocity):
    # A camera timestamp t + delta corresponds to the report at time t.
    tc,rays,valid = vision
    query = t[None,:]+OFFSETS[:,None]
    hi = np.clip(np.searchsorted(tc,query),1,len(tc)-1)
    lo = hi-1
    dt = tc[hi]-tc[lo]
    w = (query-tc[lo])/dt
    ray = rays[lo]+w[...,None]*(rays[hi]-rays[lo])
    ray /= np.maximum(1.e-8,np.linalg.norm(ray,axis=2,keepdims=True))
    speed = np.linalg.norm(velocity,axis=1)
    u = velocity/np.maximum(speed[:,None],.01)
    tangent = u[None,:,:]-(u*ray).sum(axis=2,keepdims=True)*ray
    power = (tangent*tangent).sum(axis=2)
    along = ((point-eye)*tangent).sum(axis=2)/np.maximum(power,.0001)
    ok = (w>=0)&(w<=1)&(dt<=.25)&(power>=.0064)&(speed[None,:]>8)
    return along,ok,valid[lo]&valid[hi],u


def solve(along,ok,t):
    # Independent time blocks with a guard interval. No test residual selects the prefix clock.
    pre = (t>=1.3)&(t<6.7)
    post = (t>=9.3)&(t<14.7)
    def fit(mask):
        n = (ok&mask).sum(axis=1)
        loss = (np.minimum(abs(along),80.)*(ok&mask)).sum(axis=1)/np.maximum(1,n)
        loss += (n.max()-n)*4.
        loss[n<3] = np.inf
        return int(np.argmin(loss)) if np.isfinite(loss).any() else None
    first = fit(pre)
    full = fit(pre|post)
    for name,k in zip(METHODS,(len(OFFSETS)//2,first,full,first),strict=True):
        if k is None or np.sum(ok[k]&post)<3:
            continue
        use = post&ok[k]
        estimate = np.median(along[k,use])
        if name=='difference':
            estimate -= np.median(along[k,pre&ok[k]])
        yield name,k,float(estimate),use|(pre&ok[k] if name!='raw' else False)


def simulate(scene,seed,name,accum,case_id,size_id):
    case,amount = CASES[case_id],SIZES[size_id]
    scores = accum[case_id,size_id]
    scores[:,:,0] += 1
    pos,eye,frames,labels,actor,_,schedule,stamp,noise,timing,spike,drop,_,vnoise = scene
    camera = primary(frames,labels,actor)
    if camera is None:
        return
    rng = np.random.default_rng(int(base.signature(['align',seed,name])[:16],16))
    offset = rng.uniform(-.5,.5)
    age = rng.uniform(.15,.80)
    idx = schedule[1]
    idx = idx[drop[idx]>=.15]
    abs_t = stamp[idx]
    t = abs_t-frames[0]['t']
    after = t>=8
    hidden = age*(after if case=='new_hidden_age' else ~after if case=='old_hidden_age' else np.zeros_like(after))
    actual = abs_t-hidden
    velocity = (pos(actual+.05)-pos(actual-.05))/.1+vnoise[idx]
    point = pos(actual)+noise[idx]
    if case=='arrival_only':
        t = t+np.minimum(3.,.35*np.exp(.6*timing[idx])+.8*(spike[idx]<.1))
    tc,rays,truth = camera
    if case=='calibration_drift':
        angle = np.deg2rad(rng.uniform(-.08,.08))*np.clip((tc-7.)/2,0,1)
        x,y,z = rays.T
        rays = np.stack((x*np.cos(angle)-y*np.sin(angle),x*np.sin(angle)+y*np.cos(angle),z),axis=1)
    along,ok,identity,_ = grid((tc+offset,rays,truth),t,point,eye,velocity)
    for arm,shift in enumerate((0.,amount,-amount)):
        # A unit along-velocity displacement adds its signed length to the ray residual.
        for method,k,est,use in solve(along+shift*after,ok,t):
            dest = scores[arm,METHODS.index(method)]
            if not identity[k,use].all():
                dest[2]+=1
            error = abs(est-shift)
            dest[1]+=1
            dest[3:] += (error,error**2,error<=10.,abs(est)>=20.,
                         abs(est)>=20. and est*shift>0.,est,abs(OFFSETS[k]-offset))


def run(cache,out,end,limit=None):
    if end.tzinfo is None or not 0<end.timestamp()-time.time()<=43200:
        raise ValueError('supply a zoned deadline within twelve hours')
    out.mkdir(exist_ok=True,parents=True)
    deadline = end.timestamp()
    spec = dict(views=NAMES,cases=CASES,sizes=SIZES,arms=['control','positive','negative'],
                methods=METHODS,fields=FIELDS,until=end.isoformat(),
                version=sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest())
    def stop():
        return any((p/'STOP').exists() for p in (out,out.parent,out.parent.parent))
    with base.exclusive(out):
        if (out/'study.json').exists():
            if json.loads((out/'study.json').read_text())!=json.loads(json.dumps(spec)):
                raise ValueError('resume only with matching definition')
        else:
            base.save(out/'study.json',spec)
        batches = sorted(out.glob('block-*.npz'))
        index = len(batches)
        if any(p.name!=f'block-{i:06d}.npz' for i,p in enumerate(batches)):
            raise ValueError('missing checkpoint')
        fleet = base.Fleet()
        start = index
        def status(state,cell=0):
            base.save(out/'progress.json',dict(pid=os.getpid(),state=state,blocks=index,cell=cell,
                updated=base.now(),until=end.isoformat(),views=len(NAMES)))
        status('active')
        try:
            while time.time()<deadline and not stop():
                if limit is not None and index-start>=limit:
                    return status('limit')
                if shutil.disk_usage(out).free<12*1024**3 or index>=10000:
                    return status('resource_limit')
                data = np.zeros((len(NAMES),len(CASES),len(SIZES),3,len(METHODS),len(FIELDS)))
                for c in range(len(CASES)):
                    for s in range(len(SIZES)):
                        for i,name in enumerate(NAMES):
                            if stop() or time.time()>=deadline:
                                return status('stopped' if stop() else 'deadline')
                            seed = 18000000+index*1000+10*(c*len(SIZES)+s)
                            simulate(base.draw(name,seed,cache,fleet),seed,name,data[i],c,s)
                    status('active',c+1)
                if not np.isfinite(data).all() or not np.all(data[...,0]==1):
                    raise RuntimeError('bad counters')
                path = out/f'block-{index:06d}.npz'
                tmp = path.with_suffix('.part')
                with tmp.open('wb') as f:
                    np.savez_compressed(f,counts=data,index=index)
                tmp.replace(path)
                index+=1
                status('active')
            status('stopped' if stop() else 'deadline')
        except BaseException:
            status('failed')
            raise


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--until',required=True,type=datetime.fromisoformat)
    parser.add_argument('--limit',type=int)
    args = parser.parse_args()
    run(args.cache,args.out,args.until,args.limit)
