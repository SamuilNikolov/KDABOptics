"""Compare streaming and batch estimates on one complete new API timing seed."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import api_stream as stream
from . import api_amount as estimate
from . import api_hidden_trials as study


def verify(root):
    role,seed,_ = study.SETS['test']
    ns,records = study.anchor.unpack(root/'ApiHidden'/f'{seed}.gz',seed,role)
    ns = ns.astype(int)
    a = len(study.anchor.META)
    b = a+len(study.FIELDS)
    x = records[:,b:].reshape(-1,len(study.POLICIES),len(study.FEATURES))
    rows = records[:,a:b]
    obs = estimate.inputs((records[:,:a],rows,x,ns))
    points = dict(estimate.estimates(obs,json.loads(estimate.MODEL.read_text())))
    offset = claims = 0
    elapsed = []
    delta = 0.
    for n in ns:
        monitor = stream.First()
        for j in range(offset,offset+n):
            start = perf_counter()
            result = monitor.push(rows[j])
            elapsed.append(1000.*(perf_counter()-start))
            if result is not None:
                if claims>=len(obs['end']) or j!=obs['end'][claims]:
                    raise ValueError('different first crossing')
                delta = max(delta,abs(result['signed_lower_m']-obs['floor'][claims]),
                            *(abs(result['estimates_m'][key]-v[claims]) for key,v in points.items()))
                claims += 1
                break
        offset += n
    if not claims or claims!=len(obs['end']) or delta>1.e-5:
        raise ValueError('mismatched replay')
    return dict(seed=seed,histories=len(ns),claims=claims,max_difference_m=float(delta),
                calls=len(elapsed),p95_ms=float(np.percentile(elapsed,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    print(json.dumps(verify(p.parse_args().root),allow_nan=False))
