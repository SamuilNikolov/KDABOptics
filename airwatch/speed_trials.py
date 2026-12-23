"""Controlled known-segment experiment. Analytic camera only, no truth-assisted detection."""
import argparse
import gzip
import json
from pathlib import Path
import numpy as np

from flight import Fleet
from sitegeo import enu,roof_xy,geoid
from .freshness import basis,Fix,triple
from .freshness_trials import normalize,signature
from .speed_profile import observe,profile


def experiment(fleet,key,phase,seed):
    rng = np.random.default_rng(int(signature(['profile934',key,phase,seed])[:16],16))
    start = fleet.event(key,'touchdown' if phase=='brake' else 'lineup')+3.
    def path(t):
        if phase=='level':
            return np.column_stack(((t-start-24)*60.,np.full_like(t,1000.),np.full_like(t,100.)))
        return fleet.at(t)[key][:,:3]
    n = 48
    t = start+np.arange(n)+.5+rng.uniform(-.008,.008,n)
    exposure = np.round(t*30.)/30.
    state = path(exposure)
    jitter = rng.normal(0.,.09,n)
    lag = rng.uniform(.32,.55)
    noise = rng.normal(0.,3.,(n,3))
    for i in range(1,n):
        noise[i] = .59*noise[i-1]+np.sqrt(1.-.59**2)*noise[i]
    vnoise = rng.normal(0.,.45,(n,3))
    loss = rng.random(n)<.15
    arrival = t+np.minimum(4.,.35*np.exp(.6*rng.normal(size=n))+.8*(rng.random(n)<.10))
    rot = rng.normal(0.,np.deg2rad(.01),3)
    angular = rng.normal(0.,np.deg2rad(.02),(n,3))
    eyes = {'broadside':np.zeros(3)} if phase=='level' else {
        'roof':enu(*roof_xy,28.38+geoid),'offset':enu(*roof_xy,28.38+geoid)+[-750.,900.,0.]}
    for condition in ('fixed','varying'):
        age = lag if condition=='fixed' else np.linspace(0.,lag,n)
        true = t-age-jitter
        points = path(true)+noise
        vel = (path(true+.05)-path(true-.05))/.1
        direction = normalize(vel)
        for eye_name,eye in eyes.items():
            exact = normalize(state-eye)
            rays = normalize(exact+np.cross(rot,exact)+angular)
            axes = [basis(dict(eye_enu=eye,ray_enu=ray)) for ray in rays]
            for shift in (0,25,-25,50,-50):
                samples = []
                for i in range(n):
                    if loss[i] or arrival[i]-t[i]>3.:
                        continue
                    fix = Fix(t[i],arrival[i],triple(points[i]+shift*direction[i]),.6,triple(vel[i]+vnoise[i]))
                    sample = observe(fix,axes[i],exposure[i])
                    if sample:
                        samples.append((arrival[i],sample))
                for horizon in (12,24,48):
                    data = [x for a,x in samples if a<=start+horizon]
                    result = profile(data,drift=seed>=64)
                    yield dict(seed=seed,aircraft=key,phase=phase,eye=eye_name,condition=condition,
                               shift=shift,duration=horizon,lag_s=float(lag),result=result)


def run(dest,drift=False):
    fleet = Fleet()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in range(64,128) if drift else range(64):
            for key in sorted(fleet.info):
                for phase in ('roll','brake') if key!='A320neo' else ('roll','brake','level'):
                    for item in experiment(fleet,key,phase,seed):
                        stream.write(json.dumps(item,separators=(',',':'),allow_nan=False)+'\n')
            if seed%8==7:
                print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dest',type=Path)
    p.add_argument('--drift',action='store_true')
    args = p.parse_args()
    run(args.dest,args.drift)
