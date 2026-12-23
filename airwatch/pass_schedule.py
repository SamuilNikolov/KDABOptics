"""Construct paired analytical schedules. This module never starts a study."""
from dataclasses import asdict
from itertools import product
import math

import numpy as np

from flight import sample
from .pass_assessment import decide,evaluate
from .pass_interventions import inputs,spatial
from .pass_measurements import (DISTANCE,ASPECT,SPEED,PROFILES,MAX_DRAWS,draw,innovations,
                                measure,on_pass)
from .pass_validation import check
from .phase_inputs import PHASES,geometry,onset
from .recordings import MODELS
from .reserve_protocol import identifier

REPEATS = dict(circuit=8,maneuver=20)
DELAYS = (0,200)


def strata(family):
    if family=='circuit':
        return product(MODELS,PHASES)
    if family=='maneuver':
        return product(DISTANCE,ASPECT,SPEED)
    raise ValueError('unknown station family')


def tasks():
    """Alternate replicate sign at every stratum. Never draw positions in scheduling."""
    for family,n in REPEATS.items():
        for i in range(n):
            for cell in strata(family):
                yield dict(family=family,cell=list(cell),replicate=i,sign=(-1)**i)


def station(spec):
    return spec['family'],*spec['cell'],spec['replicate']


def stream_seed(label,namespace,spec):
    if not isinstance(namespace,str) or not namespace:
        raise ValueError('expected an allocated seed namespace')
    return int(identifier([label,namespace,station(spec)])[:16],16)


def prepare(fleet,spec,namespace,split):
    """Draw geometry, then independent innovations. Randomness never depends on outcomes."""
    if split not in ('prospective','development'):
        raise ValueError('unknown split')
    if spec['family']=='circuit':
        actor,phase = spec['cell']
        t = onset(fleet,actor,phase,spec['replicate'],split)
        track = fleet.tracks[actor]
        ref = geometry(track,t)
        path = None
        skipped = 0
    elif spec['family']=='maneuver':
        path,skipped = draw(np.random.default_rng(stream_seed('geometry',namespace,spec)),*spec['cell'])
        ref = path.station()
    else:
        raise ValueError('unknown family')
    z = innovations(np.random.default_rng(stream_seed('sensors',namespace,spec)))
    def scenes():
        for k,noise in PROFILES.items():
            if path is None:
                yield k,measure(lambda x:sample(track,t+x)[:,:3],ref,z,noise)
            else:
                yield k,on_pass(path,z,noise)
    return dict(geometry=ref,redraws=skipped,path=asdict(path) if path else None),scenes()


def block(spec,metadata,scenes,methods):
    """The exact same geometry, sign and measurement draw across both delay conditions."""
    results = {}
    for key,scene in scenes:
        delta = spatial(scene,spec['sign'])
        results[key] = {}
        for h in DELAYS:
            observation = inputs(scene,delta,h)
            evidence = decide(observation)
            results[key][str(h)] = evaluate(scene,delta,*evidence,methods)
    return dict(metadata,profiles=results)


def validate(spec,data,methods):
    position = data['geometry']
    if (not all(math.isfinite(v) for v in position.values())
            or not 0<=position['aspect_deg']<=180.
            or position['range_m']<=0. or abs(position['height_above_eye_m'])>position['range_m']
            or position['speed_mps']<0. or not 0<=data['redraws']<MAX_DRAWS
            or spec['sign']!=(-1)**spec['replicate']):
        raise ValueError('invalid reference geometry')
    if spec['family']=='circuit':
        if data['path'] is not None or data['redraws'] or 'station_s' not in position:
            raise ValueError('invalid circuit sampling')
    elif spec['family']=='maneuver':
        from .analytic_pass import Pass
        path = Pass(**data['path'])
        h,v = path.clearance()
        d,a,s = spec['cell']
        if (not DISTANCE[d][0]<=path.ground_range_m<=DISTANCE[d][1]
                or not ASPECT[a][0]<=position['aspect_deg']<=ASPECT[a][1]
                or not SPEED[s][0]<=path.speed_mps<=SPEED[s][1]
                or h<300. or v<30. or position!=path.station()):
            raise ValueError('maneuver stratum or bounds changed')
    else:
        raise ValueError('unknown station family')
    if set(data['profiles'])!=set(PROFILES):
        raise ValueError('missing sensor profile')
    ref = data['profiles']['nominal']['0']
    for group in data['profiles'].values():
        if set(group)!={str(h) for h in DELAYS}:
            raise ValueError('incomplete timing pair')
        for row in group.values():
            check(row,methods)
            if (row['fixed_time']!=ref['fixed_time'] or row['fixed_target']!=ref['fixed_target']
                    or any(row['methods'][m]['early']!=group['0']['methods'][m]['early'] for m in methods)):
                raise ValueError('mismatched clocks, reference geometry or early decision')
