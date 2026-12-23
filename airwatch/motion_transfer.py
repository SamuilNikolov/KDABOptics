"""Independent analytical transfer of a fixed optional step measurement."""
from dataclasses import replace
from math import hypot,isfinite

import numpy as np

from flight import sample
from . import pass_schedule as schedule,pass_measurements as sensor,pass_interventions as shift
from . import motion_noise,release_gate
from .analytic_pass import Pass
from .phase_inputs import EYE

TAG = 'KDAB-motion917-transfer-v1'
FIRST = 30000
REPEATS = dict(circuit=18,maneuver=40)
POLICY = 'cautious14_raw18'
METHODS = ('linked','aligned_average','persistent')
CASES = (('control',0),*((a,d) for a in ('lateral','vertical') for d in (15,25,50)),
         ('sloped',25),('oblique',25),('radial',150))
INDEX = [shift.CASES.index(k) for k in CASES]
PROFILES = dict(nominal=sensor.Noise(),short=sensor.Noise(4.,.25,.03,.3,.02),
                middle=sensor.Noise(4.5,.78,.045,.8,.02,.025),
                long=sensor.Noise(5.,.96,.05,.9,.025,.055),
                rough=sensor.Noise(7.,.93,.08,.97,.035,.075),
                replacement=sensor.Noise(4.,.85,.035,.6,.02,.035))
REPLACEMENT = 7.
PRIMARY = (('nominal',0,'lateral',25),('short',0,'vertical',25),
           ('middle',0,'lateral',25),('long',0,'lateral',25),
           ('rough',200,'sloped',25),('replacement',0,'vertical',25))


def tasks():
    for f,n in REPEATS.items():
        for i in range(FIRST,FIRST+n):
            for cell in schedule.strata(f):
                yield dict(family=f,cell=list(cell),replicate=i,sign=(-1)**i)


def measurements(fleet,spec,namespace,split):
    if ((split=='prospective')!=(namespace==TAG)
            or (split=='prospective')!=(spec['replicate']>=FIRST)):
        raise ValueError('keep development and prospective draws separate')
    # prepare draws the reference path first. Its scene iterator is lazy.
    meta,_ = schedule.prepare(fleet,spec,namespace,split)
    if spec['family']=='circuit':
        track = fleet.tracks[spec['cell'][0]]
        def position(t):
            return sample(track,t+meta['geometry']['station_s'])[:,:3]
    else:
        path = Pass(**meta['path'])
        def position(t):
            return path.state(t)[0]+EYE
    def rng(k):
        return np.random.default_rng(schedule.stream_seed(k,namespace,spec))
    draws = sensor.innovations(rng('sensors'))
    scenes = {}
    for name,setting in PROFILES.items():
        s = sensor.measure(position,meta['geometry'],draws,setting)
        if name=='replacement':
            fresh = replace(draws,position=rng('replacement').normal(size=draws.position.shape))
            other = sensor.measure(position,meta['geometry'],fresh,replace(setting,position_m=REPLACEMENT))
            s = replace(s,noise=np.where((s.t>=0.)[:,None],other.noise,s.noise))
        scenes[name] = s
    return meta,scenes


def release(stamps,rays,positions):
    """The detector only gets the measured bearings, report times and relative positions."""
    obs = release_gate.evidence(stamps,rays,positions)
    codes = release_gate.release(obs,POLICY)
    vectors = np.where((codes==2)[...,None],obs['center'],obs['refit'])
    return codes,vectors


def select(codes,boundary):
    """Score the first post-boundary response. No onset goes to either estimator."""
    if np.any(codes[:,:boundary]!=codes[:1,:boundary]):
        raise ValueError('prehistory changed across interventions')
    active = codes[:,boundary:]>0
    return bool(codes[0,:boundary].any()),np.where(active.any(axis=1),boundary+active.argmax(axis=1),-1)


def revisit(t,u,p,exposure,codes,vectors,indices):
    """Batch only the causal windows required for scoring, retaining level estimates."""
    ids = np.flatnonzero(indices>=0)
    j = indices[ids]
    result = {int(i):dict.fromkeys(METHODS,vectors[i,k].tolist())
              for i,k in zip(ids,j) if codes[i,k]==2}
    use = np.isin(codes[ids,j],[1,3])
    ids,j = ids[use],j[use]
    if len(ids):
        ix = j[:,None]+np.arange(1-motion_noise.LENGTH,1)
        if ix.min()<0:
            raise ValueError('step release without complete history')
        v,_,_ = motion_noise.estimate(t[ix],u[ix],p[ids[:,None],ix],exposure[ix])
        if not np.allclose(v['linked'],vectors[ids,j],atol=1.e-6,rtol=0):
            raise ValueError('changed linked step')
        for n,i in enumerate(ids):
            result[int(i)] = {m:v[m][n].tolist() for m in METHODS}
    return result


def evaluate(s,sign):
    delta = shift.spatial(s,sign)
    x = [shift.inputs(s,delta,h) for h in schedule.DELAYS]
    positions = np.concatenate([a.reports[INDEX] for a in x])
    codes,vectors = release(s.t,s.observed,positions)
    early,j = select(codes,int(np.searchsorted(s.t,0.)))
    estimates = revisit(s.t,s.observed,positions,s.exposure,codes,vectors,j)
    # Ideal geometry and injected offsets enter only after estimation.
    axes = np.stack([s.right,np.cross(s.right,s.ray)],axis=1)
    paired = {}
    for n,h in enumerate(schedule.DELAYS):
        first = []
        for a,index in enumerate(INDEX):
            i = n*len(INDEX)+a
            k = j[i]
            if k<0:
                first.append(None)
                continue
            target = axes[k]@delta[index,k]
            if np.linalg.norm(target)<1.e-7:
                target = np.zeros(2)
            first.append(dict(time=float(s.exposure[k]),branch=int(codes[i,k]),
                              target=target.tolist(),vectors=estimates[i]))
        paired[str(h)] = first
    return dict(early=early,first=paired)


def station(fleet,spec,namespace,split):
    meta,scenes = measurements(fleet,spec,namespace,split)
    return dict(meta,profiles={k:evaluate(s,spec['sign']) for k,s in scenes.items()})


def validate(spec,record):
    g = record['geometry']
    if (not all(map(isfinite,g.values())) or not 0<=record['redraws']<sensor.MAX_DRAWS
            or not 0<=g['aspect_deg']<=180 or not g['range_m']>0 or g['speed_mps']<0.
            or abs(g['height_above_eye_m'])>g['range_m'] or spec['sign']!=(-1)**spec['replicate']):
        raise ValueError('invalid geometry')
    if spec['family']=='circuit':
        if record['path'] is not None or record['redraws'] or 'station_s' not in g:
            raise ValueError('invalid circuit')
    elif spec['family']=='maneuver':
        path = Pass(**record['path'])
        d,a,b = spec['cell']
        h,v = path.clearance()
        if (h<300. or v<30. or g!=path.station()
                or not sensor.DISTANCE[d][0]<=path.ground_range_m<=sensor.DISTANCE[d][1]
                or not sensor.ASPECT[a][0]<=g['aspect_deg']<=sensor.ASPECT[a][1]
                or not sensor.SPEED[b][0]<=path.speed_mps<=sensor.SPEED[b][1]
                or not 16<=path.period_s<=32 or not 1<=path.lateral_mps2<=4):
            raise ValueError('invalid pass')
    else:
        raise ValueError('unknown station')
    if set(record['profiles'])!=set(PROFILES):
        raise ValueError('incomplete sensor profiles')
    for group in record['profiles'].values():
        if type(group['early'])!=bool or set(group['first'])!={'0','200'}:
            raise ValueError('invalid timing conditions')
        for entries in group['first'].values():
            for (axis,size),r in zip(CASES,entries,strict=True):
                if r is None:
                    continue
                values = r['vectors']
                target = r['target']
                if (type(r['branch'])!=int or r['branch'] not in (1,2,3) or not 0<r['time']<=9.
                        or len(target)!=2 or not 0.<=hypot(*target)<=size+1.e-6
                        or (hypot(*target)==0.)!=(axis in ('control','radial'))
                        or set(values)!=set(METHODS)
                        or any(len(v)!=2 or not hypot(*v)<1.e6 for v in values.values())
                        or r['branch']==2 and any(v!=values['linked'] for v in values.values())):
                    raise ValueError('inconsistent transfer result')
