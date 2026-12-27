"""Check the first four broad test seeds against the original batch detector."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import bridge_range as model
from . import bridge_range_stream as stream
from . import bridge_size_check as check
from .bridge_range_results import radius


def verify(ds,spec,models,old):
    _,rows,_,ns = ds
    _,first,_ = next(v for v in check.predictions(rows,ns,models,old) if v[0]=='expanded')
    f,_ = model.observations(ds,models)
    points = model.estimates(f,spec['weights'])
    point = points[stream.PRIMARY]
    r = radius(spec,stream.PRIMARY,'worst','group')
    lo,hi = stream.conservative(f,point,old['calibration']['expanded']['physical'],r)
    data = np.column_stack((point,lo,hi,*(points[k] for k in stream.COMPARE)))
    negative = dict(zip(f['index'],data,strict=True))
    ticks = []
    offset = 0
    delta = 0.
    for i,n in enumerate(ns):
        rule = stream.First(spec=spec,models=models,old=old)
        for j in range(offset,offset+n):
            start = perf_counter()
            result = rule.push(rows[j])
            ticks.append((perf_counter()-start)*1000.)
            if result is None:
                continue
            if i not in first or j!=first[i][0]:
                raise ValueError('first index mismatch')
            if i in negative:
                expected = negative[i]
                values = [result['estimate_m'],*result['interval_m'],
                          *(result['alternatives_m'][k] for k in stream.COMPARE)]
                if (result['direction']=='behind')!=(expected[2]< -10.):
                    raise ValueError('different interval decision')
                delta = max(delta,float(np.max(np.abs(expected-values))))
            else:
                if result['direction']!='ahead':
                    raise ValueError('changed forward direction')
                delta = max(delta,abs(result['estimate_m']-first[i][1]))
            break
        if rule.issued!=(i in first) or delta>1.e-5:
            raise ValueError('streaming mismatch')
        offset += n
    return dict(histories=len(ns),calls=len(ticks),issued=len(first),backward=len(negative),
                max_delta_m=delta,p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    data = model.broad.data(a.root,'held')
    ds = model.base.screen.take(data,np.arange(len(data[-1])//3)<4*10*9)
    spec = model.validate(json.loads(model.MODEL.read_text()))
    old = model.base.validate(json.loads(model.base.MODEL.read_text()))
    print(json.dumps(verify(ds,spec,model.base.detectors(),old),allow_nan=False))
