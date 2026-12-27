"""Audit paired inputs and replay one cumulative rule per backward history."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import review_watch as model
from . import review_watch_stream as stream

study = model.controls.paired


def audit(cache):
    fleet = study.Fleet()
    _,start,_ = study.SETS['together']
    profiles = retained = changed = 0
    for seed in range(start,start+4):
        for name in study.clips('test'):
            scene = study.draw(name,seed,cache,fleet)
            a,b = [study.design(k,seed,name) for k in study.SETS]
            if a!=b:
                raise ValueError('different scenario draws')
            parts = [study.conditions(k,scene,name,seed,*a[1:]) for k in study.SETS]
            for case,u,v in zip(study.CASES,*parts,strict=True):
                if u[0][5]!=v[0][5] or u[1]!=v[1] or u[3:]!=v[3:]:
                    raise ValueError('different optical evidence or delivery')
                x,y = u[2],v[2]
                if any(not np.array_equal(x[k],y[k]) for k in ('point','axis','pulse')):
                    raise ValueError('different positions')
                ids = [u[4][k] for k in u[3]]
                dv = np.linalg.norm(x['velocity'][ids]-y['velocity'][ids],axis=1)
                if case=='normal' and np.any(dv>1.e-10):
                    raise ValueError('changed normal velocity')
                profiles += 1
                retained += len(ids)
                changed += int((dv>1.e-6).sum())
    if not changed:
        raise ValueError('no paired change')
    return dict(profiles=profiles,retained=retained,changed=changed)


def verify(ds,configs,spec):
    meta,rows,_,ns = ds
    f,point,rules = model.candidates(ds,configs)
    expected = {}
    for m,b,k,x in rules:
        for c in model.CALIBRATIONS:
            limit = model.threshold(spec,m,b,k,c)
            expected[m,b,k,c] = model.decide(x,limit),x
    keys = list(expected)
    offsets = np.r_[0,ns.cumsum()]
    ticks = []
    matched = 0
    maximum = 0.
    for j,i in enumerate(f['index']):
        m,b,k,c = keys[j%len(keys)]
        first,x = expected[m,b,k,c]
        watch = stream.Watch(m,b,k,c,watch_spec=spec,spec=configs[0],delay=configs[1],
                             spec_range=configs[2],old=configs[3],models=configs[4])
        clock = 1.e5
        events = []
        for h in range(offsets[i],offsets[i+1]):
            if rows[h,0]:
                clock = 1.e5+(meta[h,0]-meta[f['end'][j],0])
            t = perf_counter()
            events.extend(watch.push(rows[h],clock,rows[h,2]))
            if not watch.issued or not events or events[-1]['decision_s']==clock:
                ticks.append((perf_counter()-t)*1000.)
        events.extend(watch.advance(max(clock,1.e5+7.)))
        if len(events)!=int(first[j]>=0):
            raise ValueError('unexpected cumulative alarm count')
        if events:
            r, = events
            stage = first[j]
            if (r['direction']!='behind' or r['horizon_s']!=model.STAGES[stage]
                    or r['decision_s']<r['cutoff_s'] or r['candidate_s']!=1.e5):
                raise ValueError('timing or direction mismatch')
            maximum = max(maximum,abs(point[j]-r['estimate_m']),abs(x[j,stage]-r['statistic']))
            matched += 1
    if maximum>1.e-5:
        raise ValueError('numerical mismatch')
    return dict(histories=len(f['index']),rules=min(len(keys),len(f['index'])),matched=matched,
                max_delta=maximum,calls=len(ticks),p95_ms=float(np.percentile(ticks,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('--inputs-only',action='store_true')
    a = p.parse_args()
    print(json.dumps(audit(a.cache)),flush=True)
    if not a.inputs_only:
        configs = model.models()
        spec = model.validate(json.loads(model.MODEL.read_text()))
        for panel in study.SETS:
            ds = study.data(a.root,panel)
            part = model.delay.screen.take(ds,np.arange(len(ds[-1])//3)<8*10*9)
            print(json.dumps(dict(panel=panel,**verify(part,configs,spec)),allow_nan=False),flush=True)
