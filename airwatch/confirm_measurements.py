"""Stronger kinematic draws and cached comparisons on a held-out analytical panel."""
from dataclasses import asdict
from itertools import product
from math import isfinite

import numpy as np

from . import gate_controls,gate_trials,pass_schedule,scale_trials
from .analytic_pass import Pass
from .pass_measurements import ASPECT,DISTANCE,MAX_DRAWS,SPEED,innovations,on_pass
from .pass_interventions import inputs,spatial
from .recordings import MODELS
from .release_gate import evidence

REPEATS = dict(circuit=40,maneuver=90)
FIRST = 1000
CONTROL_START = 50000
CONTROL_REPEATS = 60


def tasks(mode):
    if mode=='controls':
        for i,a,p in product(range(CONTROL_REPEATS),MODELS,gate_controls.PROFILES):
            yield dict(actor=a,repeat=CONTROL_START+i,profile=p)
    elif mode=='shifts':
        for f,n in REPEATS.items():
            for i in range(FIRST,FIRST+n):
                for cell in pass_schedule.strata(f):
                    yield dict(family=f,cell=list(cell),replicate=i,sign=(-1)**i)
    else:
        raise ValueError('unknown mode')


def motion(rng,distance,aspect,speed):
    for i in range(MAX_DRAWS):
        bearing = rng.uniform(0.,360.)
        offset = rng.uniform(*ASPECT[aspect])*rng.choice([-1.,1.])
        path = Pass(bearing,rng.uniform(*DISTANCE[distance]),rng.uniform(80.,480.),
                    (bearing+180.+offset)%360.,rng.uniform(*SPEED[speed]),
                    rng.uniform(-.6,.6),rng.uniform(-5.,5.),rng.uniform(-.18,.18),
                    rng.uniform(2.,5.),rng.uniform(10.,16.),rng.uniform(0.,360.))
        h,v = path.clearance()
        if h>=300. and v>=30.:
            return path,i
    raise ValueError('motion draw limit')


def observations(fleet,spec,namespace,split):
    if spec['family']=='circuit':
        return pass_schedule.prepare(fleet,spec,namespace,split)
    if spec['family']!='maneuver' or split not in ('prospective','development'):
        raise ValueError('unknown geometry or split')
    def rng(k):
        return np.random.default_rng(pass_schedule.stream_seed(k,namespace,spec))
    path,skipped = motion(rng('geometry'),*spec['cell'])
    z = innovations(rng('sensors'))
    scenes = ((k,on_pass(path,z,noise)) for k,noise in pass_schedule.PROFILES.items())
    return dict(geometry=path.station(),redraws=skipped,path=asdict(path)),scenes


def station(fleet,spec,methods,namespace,split):
    meta,scenes = observations(fleet,spec,namespace,split)
    data = scale_trials.profiles(dict(spec,source=namespace),scenes)
    result = {}
    for k,s in data.items():
        delta = spatial(s,spec['sign'])
        result[k] = {}
        for h in pass_schedule.DELAYS:
            x = inputs(s,delta,h)
            obs = evidence(x.stamps,x.rays,x.reports[gate_trials.INDEX])
            result[k][str(h)] = gate_trials.assess(s,delta[gate_trials.INDEX],obs,methods)
    return dict(meta,profiles=result)


def check_geometry(spec,r):
    g = r['geometry']
    if (spec['sign']!=(-1)**spec['replicate'] or not 0<=r['redraws']<MAX_DRAWS
            or not all(isfinite(x) for x in g.values()) or g['speed_mps']<0.
            or not 0.<=g['aspect_deg']<=180. or not g['range_m']>0.
            or abs(g['height_above_eye_m'])>g['range_m']):
        raise ValueError('bad station')
    if spec['family']=='circuit':
        if r['path'] is not None or r['redraws'] or 'station_s' not in g:
            raise ValueError('bad circuit')
    elif spec['family']=='maneuver':
        p = Pass(**r['path'])
        h,v = p.clearance()
        d,a,s = spec['cell']
        if (p.station()!=g or h<300. or v<30. or not 10.<=p.period_s<=16.
                or not 2.<=p.lateral_mps2<=5. or abs(p.vertical_mps2)>.18
                or abs(p.longitudinal_mps2)>.6 or abs(p.climb_mps)>5.
                or not DISTANCE[d][0]<=p.ground_range_m<=DISTANCE[d][1]
                or not ASPECT[a][0]<=g['aspect_deg']<=ASPECT[a][1]
                or not SPEED[s][0]<=p.speed_mps<=SPEED[s][1]):
            raise ValueError('invalid trajectory')
    else:
        raise ValueError('bad family')


def check_shift(spec,r,methods):
    check_geometry(spec,r)
    if set(r['profiles'])!=set(gate_trials.PROFILES):
        raise ValueError('missing measurement profile')
    for pair in r['profiles'].values():
        if set(pair)!={'0','200'}:
            raise ValueError('missing clock offset')
        for group in pair.values():
            if set(group)!=set(methods):
                raise ValueError('different policy')
            for m,row in group.items():
                base = group[m.split('_')[0]]
                if (type(row['early'])!=bool or row['early']!=pair['0'][m]['early']
                        or row['early'] and not base['early']):
                    raise ValueError('unexpected prehistory')
                for (axis,_),t,e,a,b,prior in zip(gate_trials.CASES,row['time'],row['error'],
                        row['aligned'],row['branch'],base['time'],strict=True):
                    if (type(a)!=bool or type(b)!=int or not 0<=b<=3
                            or (t is None)!=(e is None) or (t is None)!=(b==0)
                            or a and (t is None or axis in ('control','radial'))
                            or t is not None and (prior is None or t<prior or not 0.<t<9. or not 0.<=e<1.e6)
                            or m=='angle60' and b==3):
                        raise ValueError('inconsistent release')


def control(fleet,spec,methods):
    data = list(gate_controls.packets(fleet,**spec))
    return gate_controls.summarize(data,*gate_controls.replay(data,methods))


def check_control(spec,r,methods):
    n = 4800 if spec['actor'] in ('A320neo','B739') else 3000
    q = n*9//10 if spec['profile']=='both' else n-5
    records = r['methods']
    if r['packets']!=n or r['paired']!=q or set(records)!=set(methods):
        raise ValueError('invalid exposure')
    for m,y in records.items():
        base = records[m.split('_')[0]]
        if (set(y)!={'starts','active','clusters','jumps','levels','blocks'}
                or any(type(x)!=int or x<0 for x in y.values())
                or not y['clusters']<=y['starts']<=y['active']<=q
                or bool(y['active'])!=bool(y['clusters'])
                or y['starts']!=y['jumps']+y['levels']+y['blocks']
                or y['active']>base['active'] or base['active']<records['angle60']['active']
                or m=='angle60' and y['blocks']):
            raise ValueError('inconsistent responses')
