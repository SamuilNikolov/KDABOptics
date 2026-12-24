"""Continuous-amplitude training and unseen test magnitudes for the 1 Hz replay."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import triple
from .freshness_trials import clips,draw,signature
from .latency_bank import PROFILES,SHIFTS,histories,simulate

HELD = ('A320neo','DA62')
TRAIN = (10100,48)
CAL = (10200,32)
TEST = (10300,48)
EXTRA = {'continuous':(760000,32),'challenge':(761000,32),
         'interval':(763000,24),'validation':(762000,32),'replication':(764000,24)}
CASES = ('ordinary','hidden','partial','recovery','hidden_later','recovery_later')
STRESS = ('ordinary','hidden','recovery','hidden_later','recovery_later','hidden_prior',
          'recovery_prior','drift','gap','random_age','rough')
SCENARIOS = {'continuous':PROFILES,'challenge':CASES,'interval':STRESS,'validation':STRESS,
             'replication':CASES}
EXTERNAL = ('challenge','validation','replication')


def held(name):
    return name.rsplit('_',1)[-1] in HELD


def amplitudes(role,seed,name):
    if role in ('continuous','interval','validation'):
        rng = np.random.default_rng(int(signature(['amplitudes',seed,name])[:16],16))
        a,b = np.round(rng.uniform([7.,36.],[36.,72.]),3)
    elif role=='challenge':
        a,b = ((15,35) if seed%2==0 else (55,65))
    elif role=='replication':
        a,b = 18,42
    else:
        raise ValueError('unknown split')
    return (0,float(a),-float(a),float(b),-float(b))


def rescale(scene,packets,start,shifts,extend=False):
    """Keep the original velocity, observations, loss and noise in every arm."""
    out = {}
    for i,(fix,points) in packets.items():
        zero = np.array(points[0])
        axis = (np.array(points[25])-zero)/25.
        if scene[7][i]<start:
            axis[:] = 0.
        elif extend and np.linalg.norm(axis)<1.e-6:
            # The new shift begins before the old clock boundary. Use the
            # simulated tangent at the reported epoch for these extra samples.
            before,after = scene[0](np.array([fix.t-.05,fix.t+.05]))
            axis = (after-before)/np.linalg.norm(after-before)
        elif abs(np.linalg.norm(axis)-1.)>1.e-6:
            raise ValueError('only coincident or delayed onsets can reuse the original direction')
        out[i] = fix,{k:triple(zero+d*axis) for k,d in zip(SHIFTS,shifts,strict=True)}
    return out


def generate(folder,role,seed):
    fleet = Fleet()
    for name in sorted(clips()):
        if held(name)!=(role in EXTERNAL):
            continue
        scene = draw(name,seed,folder,fleet)
        shifts = amplitudes(role,seed,name)
        for p,start,_,packets,repeats in histories(scene,seed,name):
            for suffix,offset in [('',0.),('_later',2.),('_prior',-2.)]:
                if p+suffix not in SCENARIOS[role]:
                    continue
                onset = start+offset
                data = rescale(scene,packets,onset,shifts,extend=offset<0.)
                rows = simulate(scene,onset,data,repeats)
                yield dict(seed=seed,clip=name,profile=p+suffix,
                           rows={str(s):rows[k] for k,s in zip(SHIFTS,shifts,strict=True)})


def extra(folder,role):
    first,count = EXTRA[role]
    names = {n for n in clips() if held(n)==(role in EXTERNAL)}
    expected = {(n,p) for n in names for p in SCENARIOS[role]}
    for seed in range(first,first+count):
        seen = set()
        with gzip.open(folder/f'{seed}.gz','rt',encoding='utf8') as f:
            for line in f:
                rec = json.loads(line)
                key = rec['clip'],rec['profile']
                if key not in expected or key in seen or seed!=rec['seed']:
                    raise ValueError('unexpected record')
                if set(map(float,rec['rows']))!=set(amplitudes(role,seed,key[0])):
                    raise ValueError('incorrect magnitudes')
                seen.add(key)
                yield rec
        if seen!=expected:
            raise ValueError('missing scenarios')


def write(cache,out,role):
    out.mkdir(parents=True,exist_ok=True)
    start,n = EXTRA[role]
    for seed in range(start,start+n):
        dest = out/f'{seed}.gz'
        if dest.exists():
            continue
        temp = dest.with_suffix('.part')
        with gzip.open(temp,'wt',encoding='utf8',compresslevel=2) as f:
            for rec in generate(cache,role,seed):
                f.write(json.dumps(rec,separators=(',',':'),allow_nan=False)+'\n')
        temp.rename(dest)
        print('Completed',seed,flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cache',type=Path)
    cli.add_argument('out',type=Path)
    args = cli.parse_args()
    for role in EXTRA:
        write(args.cache,args.out,role)
