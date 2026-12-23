"""Full simulated circuits with analytically observed bearings and no spatial change."""
from collections import Counter

import numpy as np

from flight import sample
from .gap_evidence import Packet
from .geometry import unit
from .phase_inputs import EYE,FPS,basis
from .reserve_protocol import identifier
from .startup_region import Startup,POLICIES

HZ = 5
CONDITIONS = ('matched','larger_noise','short_memory','switch','clock','rough_bearing',
              'interrupted','interrupted_noisy','combined')
STAGES = ('cold','roughness','ready')


def packets(fleet,actor,seed,condition):
    """No prehistory. Preserve the same measurement draws over all treatments."""
    if condition not in CONDITIONS:
        raise ValueError('unknown circuit condition')
    period = fleet.info[actor]['period']
    track = fleet.tracks[actor]
    rng = np.random.default_rng(int(identifier(['startup853',actor,seed])[:16],16))
    tick = np.arange(int(np.ceil(period*HZ)))
    t = (tick+.22+rng.uniform(-.065,.065,len(tick)))/HZ
    t = t[t<period]
    n = len(t)
    exposure = np.ceil(t*FPS)/FPS
    rng_angles = rng.normal(size=(n,2))
    alignment = rng.normal(0.,.015,2)
    noise = rng.normal(size=(n,3))
    jitter = np.clip(rng.normal(0.,.04,n),-.12,.12)
    switch = (t%60)>=30.
    delay = np.zeros(n)
    if condition=='clock':
        delay = -.2*switch
    elif condition=='combined':
        delay = np.clip(-.2*switch+jitter,-.25,.25)
    position = sample(track,t+delay)[:,:3]
    rays,right,up = basis(sample(track,exposure)[:,:3])
    sigma = .06 if condition in ('rough_bearing','combined') else .02
    angles = np.radians(rng_angles*sigma+alignment)
    observed = unit(rays+right*angles[:,0,None]+up*angles[:,1,None])
    rho = .4 if condition=='short_memory' else .9
    corr = rho**(np.diff(t)/.2)
    noise[1:] *= np.sqrt(1.-corr**2)[:,None]
    for j,r in enumerate(corr,1):
        noise[j] += r*noise[j-1]
    if condition in ('larger_noise','interrupted_noisy'):
        noise *= 6.
    elif condition in ('combined','switch'):
        noise *= np.where(switch,6.,3.)[:,None]
    else:
        noise *= 3.
    interrupted = condition in ('interrupted','interrupted_noisy','combined')
    for i,(stamp,when,point,ray) in enumerate(zip(t,exposure,position+noise,observed,strict=True)):
        lost = interrupted and stamp%20>=19.
        obs = None if lost else dict(track=1,eye_enu=EYE,ray_enu=ray)
        yield Packet(float(stamp),float(when),point,i,obs,1)


def evaluate(stream):
    engine = Startup()
    data = {m:Counter() for m in POLICIES}
    last = {}
    count = 0
    for p in stream:
        count += 1
        row = engine.push(p)
        if row is None:
            continue
        for m,result in row['outcomes'].items():
            a = data[m]
            a['opportunities'] += 1
            if not result['measured']:
                continue
            stage = row['stage']
            a['measured'] += 1
            a[stage] += 1
            a['active'] += result['active']
            if result['onset']:
                a['episodes'] += 1
                a[stage+'_starts'] += 1
                if p.available-last.get(m,-1.e6)>10.:
                    a['clusters'] += 1
                last[m] = p.available
    fields = ('opportunities','measured','active','episodes','clusters',*STAGES,
              *(s+'_starts' for s in STAGES))
    return [dict(policy=m,packets=count,**{k:a[k] for k in fields}) for m,a in data.items()]
