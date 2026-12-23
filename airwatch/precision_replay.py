"""Revisit exact, previously archived development releases, with no changes to alert times."""
from itertools import product

import numpy as np

from . import gate_trials as original,step_precision as precision

CHOICE = 'cautious14_raw18'
CASES = tuple(product(('lateral','vertical'),(25,50)))
STEPS = (1,3)


def history(x,index,j):
    if not precision.linked.LENGTH-1<=j<len(x.stamps):
        raise ValueError('incomplete step history')
    s = slice(j+1-precision.linked.LENGTH,j+1)
    return x.stamps[s],x.rays[s],x.reports[index,s]


def station(fleet,spec,record):
    meta,scenes = original.prepare(fleet,spec,original.TAG,'development')
    profiles = original.scale_trials.profiles(dict(spec,source=original.TAG),scenes)
    if any(meta[k]!=record[k] for k in meta):
        raise ValueError('different development station')
    windows,keys = [],[]
    score = {}
    for p,scene in profiles.items():
        delta = original.spatial(scene,spec['sign'])
        for delay in original.DELAYS:
            x = original.inputs(scene,delta,delay)
            prior = record['profiles'][p][str(delay)][CHOICE]
            for axis,size in CASES:
                k = (p,delay,axis,size)
                i = original.CASES.index((axis,size))
                index = original.ALL.index((axis,size))
                time = prior['time'][i]
                code = prior['branch'][i]
                j = None
                if code in STEPS:
                    j = int(np.argmin(abs(scene.exposure-time)))
                    if abs(scene.exposure[j]-time)>1.e-7:
                        raise ValueError('different recorded exposure time')
                    windows.append(history(x,index,j))
                    keys.append(k)
                score[k] = (prior,i,j,scene,delta[index])
    estimates = {}
    if keys:
        values,_ = precision.estimate(*(np.stack(items) for items in zip(*windows,strict=True)))
        estimates = {k:{m:x[i] for m,x in values.items()} for i,k in enumerate(keys)}
    # Control outcomes, actual directions, true displacement and first errors
    # are consumed only after finalizing all changed vectors.
    for k,(prior,i,j,s,d) in score.items():
        t,code = prior['time'][i],prior['branch'][i]
        quiet = not prior['early'] and prior['time'][0] is None
        methods = {}
        if k in estimates:
            right = s.right[j]
            up = np.cross(right,s.ray[j])
            target = np.array([right@d[j],up@d[j]])
            for m,v in estimates[k].items():
                methods[m] = (float(np.linalg.norm(v-target)),bool(v@target>0.))
            err,aligned = methods['linked']
            if abs(err-prior['error'][i])>1.e-6 or aligned!=prior['aligned'][i]:
                raise ValueError('different baseline step')
            # Use the original stored precision consistently for the 5 m criterion.
            methods = {m:(round(e,7),a) for m,(e,a) in methods.items()}
        else:
            methods = {m:(prior['error'][i],prior['aligned'][i]) for m in precision.METHODS}
        yield k,quiet,t,code,methods
