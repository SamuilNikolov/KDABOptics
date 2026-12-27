"""Matched 1 Hz intervention study. All extra measurement clocks are simulated."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,normalize,signature
from .joint_fault_trials import release,plan as source,SIZES,OFFSETS
from .latency_run import exclusive,save
from .pulse_trials import schedule
from .revision_trials import clips,sample
from .state_stamp import LagFilter,project

SETS = dict(dev=('train',804000,24),test=('test',805008,120))
CASES = ('baseline','onset','recovery','drift','position_only','outage','high_jitter')
METHODS = ('raw','pulse','ideal','ms20','ms50','ms100','ms200','constant','jump',
           'missing','hold','smooth')
FIELDS = ('response','verified','early','delay','first','revised','speed','updates')
SHAPE = (len(CASES),len(METHODS),3,len(FIELDS))
LIMIT = 128*1024**2


def design(split,seed):
    _,first,n = SETS[split]
    i = seed-first
    if not 0<=i<n:
        raise ValueError('invalid seed')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def stamps(t,actual,noise,bias,jump,mask,method):
    if method=='raw':
        return [None]*len(t)
    if method=='pulse':
        return t
    if method=='ideal':
        return actual
    if method not in METHODS:
        raise ValueError('unknown stamp')
    sigma = dict(ms20=.02,ms100=.1,ms200=.2,smooth=.1).get(method,.05)
    observed = actual+sigma*noise
    if method=='constant':
        return observed+bias
    if method=='jump':
        return observed+jump
    if method in ('missing','hold'):
        return [None if m else x for m,x in zip(mask,observed,strict=True)]
    return observed


def prepare(data,selected,truth,observed,smooth):
    # truth is solely the simulator's lookup from a snapshot to its payload.
    # The filter consumes measured timestamps only, in bridge release order.
    points = data['point'].copy()
    seen = set()
    adjust = LagFilter()
    for i,(epoch,_) in selected.items():
        j = truth[i]
        if j in seen:
            raise ValueError('repeated position payload')
        seen.add(j)
        stamp = observed[j]
        if smooth:
            stamp = adjust.observe(epoch,stamp)
        points[j] = project(points[j],data['velocity'][j],epoch,stamp)
    return dict(data,point=points)


def conditions(scene,name,seed):
    rng = np.random.default_rng(int(signature(['state_stamp',name,seed])[:16],16))
    zero = scene[2][0]['t']
    switch = zero+rng.uniform(4.5,9.5)
    extra = rng.uniform(.10,.75)
    drift_at = zero+rng.uniform(3.,11.)
    amount = rng.uniform(.75,3.25)*rng.choice((-1.,1.))
    _,_,source,events,truth = next(schedule(scene,name,seed))
    t = source['pulse']
    phase = rng.uniform(-.08,.08)
    jitter = rng.normal(0.,.09,len(t))
    noise = rng.normal(0.,3.,(len(t),3))
    dv = rng.normal(0.,.45,noise.shape)
    for i,dt in enumerate(np.diff(t),1):
        for x,r in ((jitter,.15**dt),(noise,.9**(dt/.2))):
            x[i] = r*x[i-1]+np.sqrt(1.-r*r)*x[i]
    outage = zero+rng.uniform(4.,9.)
    partial = [e for e in events if e[1] or not outage<=t[e[2]]<outage+2.5]
    all_released = release(scene,events)
    limited = release(scene,partial)
    tag_noise = np.clip(rng.normal(size=len(t)),-3.,3.)
    bias = rng.choice((-1.,1.))*.15
    jump = rng.choice((-1.,1.))*.30*(t>=switch)
    missing = (rng.random(len(t))<.3)|((t>=outage)&(t<outage+2.5))
    pos = scene[0]
    for case in CASES:
        stale = (t<switch if case=='recovery' else t>=switch) & (case!='baseline')
        # Common age floor before the switch. The trajectory is sampled at
        # the actual state time, with age bounded even under high jitter.
        normal = t-np.clip(.25+phase+jitter*(1.8 if case=='high_jitter' else 1.),.001,.60)
        actual = normal-extra*stale
        vt = normal if case=='position_only' else actual
        velocity = (pos(vt+.05)-pos(vt-.05))/.1
        axis = normalize(velocity)
        if case=='drift':
            velocity += axis*(amount*np.clip((t-drift_at)/2.,0.,1.))[:,None]
        data = dict(point=pos(actual)+noise,pulse=t,axis=axis,velocity=velocity+dv)
        selected = limited if case=='outage' else all_released
        yield case,switch,data,selected,truth,(t,actual,tag_noise,bias,jump,missing)


def compact(event):
    if event is None:
        return np.zeros(len(FIELDS))
    first,last = event['updates'][0],event['updates'][-1]
    return (1.,event['verified'],event['early'],event['delay'],first['estimate_m'],
            last['estimate_m'],event['first']['speed'],last['n']-first['n'])


def trial(scene,name,seed,split,stopped=lambda:False):
    size,offset = design(split,seed)
    result = np.zeros(SHAPE,dtype='<f4')
    for c,(case,switch,data,selected,truth,args) in enumerate(conditions(scene,name,seed)):
        if case!=CASES[c]:
            raise ValueError('unexpected condition')
        for m,method in enumerate(METHODS):
            if stopped():
                return None
            series = prepare(data,selected,truth,stamps(*args,method),method in ('smooth','hold'))
            arms = sample(scene,series,selected,truth,switch+offset,size,case,seed,name)
            result[c,m] = [compact(arms[k]) for k in ('0','1','-1')]
    if not np.isfinite(result).all():
        raise ValueError('nonfinite estimates')
    return result


def plan():
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('state_stamp_trials','state_stamp')})


def decode(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('damaged trial')
    return np.frombuffer(blob[40:],dtype='<f4').reshape(len(clips(role)),*SHAPE)


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        if not manifest.exists():
            save(manifest,plan())
        fleet = Fleet()
        size = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stopped():
            return (time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists())
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                path = folder/f'{seed}.gz'
                if stopped() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                if path.exists():
                    decode(path,seed,role)
                    continue
                batch = []
                for name in clips(role):
                    a = trial(draw(name,seed,cache,fleet),name,seed,split,stopped)
                    if a is None:
                        return
                    batch.append(a)
                raw = np.stack(batch).tobytes()
                blob = seed.to_bytes(8,'little')+sha256(raw).digest()+raw
                data = gzip.compress(blob,compresslevel=3,mtime=0)
                if stopped() or size+len(data)>LIMIT:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(data)
                decode(tmp,seed,role)
                tmp.replace(path)
                size += len(data)
                print(split,seed,size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a UTC deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
