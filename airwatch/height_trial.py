"""Separate a constant vertical discrepancy from time and horizontal drift."""
from itertools import product

import numpy as np

from .axis_profile import MODELS,compare
from .clock_trial import (CASES as ORIGINAL,DURATIONS,SIGMAS,TIMES,intervention,
                          measurements,onset,geometry)

EXTRA = ('east_drift','north_drift','up_east_drift','up_lateral_drift','up_clock')
CASES = ORIGINAL+EXTRA
BOUND = .25
ARMS = MODELS+('selected',)


def scenarios(track,station,sign):
    """Add constant EN velocity errors and mixed changes to the original clock grid."""
    for case in ORIGINAL:
        points,shift,delta = intervention(track,station,case,sign)
        # The lateral ramp has no vertical component. A changing radial
        # vector has no constant height target even when the camera is fixed.
        up = float(delta[2]) if delta is not None else (0. if case=='drift2' else None)
        yield case,points,up
    base = intervention(track,station,'quiet',sign)[0]
    east = base+sign*2.*TIMES[:,None]*[1.,0.,0.]
    north = base+sign*2.*TIMES[:,None]*[0.,1.,0.]
    yield 'east_drift',east,0.
    yield 'north_drift',north,0.
    rise = sign*10.
    for label,points in [('up_east_drift',east),('up_lateral_drift',intervention(track,station,'drift2',sign)[0]),
                         ('up_clock',intervention(track,station,'clock',sign)[0])]:
        yield label,points+[0.,0.,rise],rise


def select(fits):
    """Screen for horizontal drift before choosing the reported vertical interval.

    The thresholds are development heuristics. In particular, inspecting
    fit quality before interval selection may change empirical coverage.
    """
    base = fits['constant']
    winner = 'constant'
    best = base['loss']
    for mode,penalty in [('lateral',9.),('horizontal',12.)]:
        candidate = fits[mode]
        cost = candidate['loss']+penalty*candidate['scatter']
        if cost<best:
            winner,best = mode,cost
    return winner


def observation(fit):
    value = fit['axes'].get('up',{})
    valid = value.get('status')=='bounded'
    return dict(status=value.get('status',fit['status']),estimate_m=value.get('estimate_m'),
                low_m=value.get('low_m'),high_m=value.get('high_m'),sign=value.get('sign',0),
                scatter=fit['scatter'],valid=valid)


def evaluate(times,rays,rates,reports,sigma):
    fits = compare(times,rays,rates,reports,sigma=sigma,bound=BOUND)
    winner = select(fits)
    for arm in ARMS:
        mode = winner if arm=='selected' else arm
        yield dict(arm=arm,mode=mode,**observation(fits[mode]))


def measure(fleet,spec,reference):
    sign = (-1)**spec['seed']
    actor = spec['actor']
    track = fleet.tracks[actor]
    station = onset(fleet,actor,spec['phase'],spec['seed'],'development')
    if geometry(track,station)!=reference['reference'] or sign!=reference['sign']:
        raise ValueError('station geometry or sign differs')
    rays,rates,noise = measurements(track,station,spec)
    refs = {(r['case'],r['sigma'],r['duration']):r for r in reference['rows'] if r['bound']==BOUND}
    rows = []
    for case,points,target in scenarios(track,station,sign):
        for sigma,duration in product(SIGMAS,DURATIONS):
            use = abs(TIMES)<=duration/2
            data = list(evaluate(TIMES[use],rays[use],rates[use],points[use]+sigma*noise[use],sigma))
            ref = refs.get((case,sigma,duration))
            if ref:
                if abs(data[0]['scatter']-ref['scatter'])>1.e-6:
                    raise ValueError('different constant model')
                if ref['up_error_m'] is not None and abs(abs(data[0]['estimate_m']-target)-ref['up_error_m'])>1.e-5:
                    raise ValueError('different clock baseline')
            for r in data:
                rows.append(dict(case=case,sigma=sigma,duration=duration,expected_m=target,
                                 vector=ref['status']=='conditional' if ref else None,**r))
    return rows
