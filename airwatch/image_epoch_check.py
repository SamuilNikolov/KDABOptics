"""Check batch outcomes against release-by-release input without evaluation labels."""
import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from . import image_epoch as model
from . import image_epoch_results as results
from .image_epoch_stream import Reader


def check(ds,spec,source,method,budget):
    cut = spec['cuts'][source][method][budget]
    return verify(ds,source,method,cut,model.batch(ds,source),
                  lambda:Reader(spec,source,method,budget))


def verify(ds,source,method,cut,batches,reader_factory):
    sample = model.measurement(ds[3],source)[0]
    expected = (results.first(len(ds[1]),idx,screens[method],labels,y,method,cut,ds[3][:,0])
                for idx,_,screens,labels,y in batches)
    return verify_decisions(ds,sample,expected,reader_factory)


def verify_decisions(ds,sample,decisions,reader_factory):
    """Replay all arrivals, even if a batch policy skipped untagged reports."""
    lengths,ns,c,r = ds
    if sample.shape!=(len(r),):
        raise ValueError('expected one timestamp field per release')
    frames = []
    for group in np.split(c,np.cumsum(lengths)[:-1]):
        tape = []
        for row in sorted(group,key=lambda v:v[1]):
            objects = [obj[:4].tolist() for obj in row[2:].reshape(-1,5) if obj[3]>0.]
            tape.append((row[1],row[0],objects))
        frames.append(tape)
    calls = []
    issued = []
    worst = 0.
    for sign,expected in zip(model.SIGNS,decisions,strict=True):
        offset = 0
        for i,n in enumerate(ns.tolist()):
            reader = reader_factory()
            camera = frames[i//len(model.study.CASES)]
            k = 0
            for j in range(offset,offset+n):
                now,api = r[j,:2]
                while k<len(camera) and camera[k][0]<=now:
                    reader.frame(*camera[k])
                    k += 1
                stamp = float(sample[j]) if np.isfinite(sample[j]) else None
                point = r[j,2:5]+sign*r[j,16:19]
                start = perf_counter_ns()
                reader.report(now,api,stamp,point,r[j,5:8])
                calls.append((perf_counter_ns()-start)/1.e6)
            offset += n
            value = reader.first
            if bool(value)!=expected['issued'][i]:
                raise AssertionError(('decision',sign,i))
            if value:
                if value['release_s']!=expected['time'][i]:
                    raise AssertionError(('release',sign,i))
                err = abs(value['displacement_m']-expected['point'][i])
                if not err<=1.e-6:
                    raise AssertionError(('estimate',sign,i,err))
                worst = max(worst,err)
        issued.append(int(expected['issued'].sum()))
    return dict(histories=len(ns)*3,reports=len(calls),issued=issued,
                max_error_m=float(worst),report_p95_ms=float(np.percentile(calls,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--source',choices=model.SOURCES,default='ms50')
    p.add_argument('--method',choices=model.METHODS,default='agreement')
    p.add_argument('--budget',choices=model.BUDGETS,default=model.BUDGETS[0])
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    spec = model.validate(json.loads(a.model.read_text()))
    print(json.dumps(check(model.study.data(a.root,'test',count=a.count),
                           spec,a.source,a.method,a.budget)))
