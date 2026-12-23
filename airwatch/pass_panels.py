"""Paired station summaries. Inputs are completed measurement receipts, never images."""
from itertools import product

import numpy as np

from .dose_report import quantiles
from .pass_assessment import CASES,metrics
from .pass_measurements import PROFILES
from .pass_schedule import DELAYS,station
from .station_precision import binary

BASELINE = 'peak'
KEY_CASES = (('control',0),('lateral',25),('vertical',15),('oblique',25),
             ('forward',100),('radial',150),('sloped',25))
DETAIL = ('nominal','combined')
PRIMARY = (('nominal','lateral',25,'prompt_accurate'),
           ('slow','lateral',25,'prompt_accurate'),
           ('slow','control',0,'raw'),
           ('combined','control',0,'raw'))
# Two families, two arm proportions and their paired difference for each endpoint.
ALPHA = .05/(2*len(PRIMARY)*3)


def counts(records):
    summary = [metrics(a) for a in records]
    return {k:np.stack([row[k] for row in summary]) for k in summary[0]}


def outcome(group,key):
    return np.asarray([r[key] for r in group],dtype=float)


def measure(group,policy):
    records = [a['methods'][policy] for a in group]
    y = counts(records)
    prompt = y['prompt']
    signal = np.array([k not in ('control','radial') for k,_ in CASES])
    y.update(contaminated=signal & ~y['quiet'],
             silent=signal & y['quiet'] & ~y['raw'],
             direction_failed=y['paired'] & ~y['signed'],
             late=y['signed'] & ~prompt,
             imprecise=prompt & ~y['prompt_accurate'])
    stats = {k:s.sum(axis=0).tolist() for k,s in y.items()}
    for k in ('fixed_error','fixed_target'):
        quantiles(stats,k,outcome(group,k))
    # Up here is the optical tangent axis and is not geographic vertical.
    for k in ('right_error','up_error'):
        quantiles(stats,k,np.abs(outcome(group,k)))
        quantiles(stats,k+'_signed',outcome(group,k))
    for subset,fields in [('signed',('time','target','estimate','first_error','rolling_error','estimate_error')),
                          ('followed',('follow_time','follow_error')),
                          ('fit',('enu_error','change_error','onset_delta','altitude_jump_error'))]:
        for field in fields:
            values = np.abs(outcome(records,field))
            quantiles(stats,field,np.where(y[subset],values,np.nan))
    quantiles(stats,'initial_matched',np.where(y['followed'],outcome(records,'first_error'),np.nan))
    quantiles(stats,'altitude_jump_signed',np.where(y['fit'],outcome(records,'altitude_jump_error'),np.nan))
    return stats,y


def labels(spec,meta):
    g = meta['geometry']
    r = g['range_m']
    a = g['aspect_deg']
    return ('range_lt1500' if r<1500. else 'range_1500to2999' if r<3000. else 'range_ge3000',
            'aspect_nose' if a<45. else 'aspect_side' if a<135. else 'aspect_tail',
            'speed_lt50' if g['speed_mps']<50. else 'speed_ge50')


def panels(blocks,methods):
    family = blocks[0][0]['family']
    if (len({station(s) for s,_ in blocks})!=len(blocks)
            or any(s['family']!=family for s,_ in blocks)
            or len(methods)!=2 or methods[0]!=BASELINE or methods[1]==BASELINE):
        raise ValueError('expected a paired family and two methods')
    specs = [s for s,_ in blocks]
    scopes = {}
    for i,(s,a) in enumerate(blocks):
        for label in labels(s,a):
            scopes.setdefault(label,[]).append(i)
    all_rows,detail,precision = [],[],[]
    for profile,delay in product(PROFILES,DELAYS):
        group = [a['profiles'][profile][str(delay)] for _,a in blocks]
        arms = {}
        for m in methods:
            stats,y = measure(group,m)
            arms[m] = y
            ref = arms[BASELINE]
            for i,(axis,size) in enumerate(CASES):
                info = dict(family=family,profile=profile,delay_ms=delay,method=m,
                            axis=axis,size=size,stations=len(group))
                for metric in ('signed','prompt_accurate','raw'):
                    a,b = y[metric][:,i],ref[metric][:,i]
                    info[metric+'_gained'] = int(np.sum(a & ~b))
                    info[metric+'_lost'] = int(np.sum(b & ~a))
                all_rows.append(dict(info,**{k:v[i] for k,v in stats.items()}))
                if profile not in DETAIL or delay!=0 or (axis,size) not in KEY_CASES:
                    continue
                for scope,indices in sorted(scopes.items()):
                    sub = {k:int(y[k][indices,i].sum()) for k in y}
                    detail.append(dict(family=family,profile=profile,method=m,axis=axis,
                                       size=size,scope=scope,stations=len(indices),**sub))
        for key,axis,size,metric in PRIMARY:
            if key!=profile or delay!=0:
                continue
            i = CASES.index((axis,size))
            # The sign is deterministic by replicate. Condition on it in the variance.
            data = [(tuple(s['cell'])+(s['sign'],),station(s),
                     bool(arms[methods[1]][metric][j,i]),bool(arms[BASELINE][metric][j,i]))
                    for j,s in enumerate(specs)]
            values = binary(data,ALPHA)
            panel = dict(family=family,profile=profile,axis=axis,size=size,endpoint=metric,
                         candidate=methods[1],reference=BASELINE)
            for k,v in values.items():
                if isinstance(v,dict):
                    panel.update({k+'_'+name:x for name,x in v.items()})
                else:
                    panel[k] = v
            precision.append(panel)
    return all_rows,detail,precision
