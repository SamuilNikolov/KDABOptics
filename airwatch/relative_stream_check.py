"""Match streaming first decisions to frozen batch replay including missing tags."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import counter_clock as rules
from . import counter_trials as study
from . import relative_clock as model
from .relative_stream import First,Replay,demo
from .split_scan_model import first_pass


def verify(root,panel,spec):
    _,rows,ns,tags = study.source.read(root,panel,'test')
    counter = study.read(root,panel)
    m,_ = study.source.study(panel,'test')
    role,seed,_ = m.SETS['test']
    ns = ns[:27*len(study.source.clips(role))]
    n = ns.sum()
    rows = rows[:n]
    a = tags[:n,study.source.CLOCKS.index('standard')]
    calls = []
    counts = {}
    for clock in ('full','loss'):
        b = counter[:n,study.FIELDS.index(clock)]
        _,_,z,d = next(item for item in rules.paired(rows,ns,a,b,spec) if item[0]=='veto')
        where = first_pass(z,ns,spec['cuts']['nominal']['learn'])
        counts[clock] = int((where<n).sum())
        def value(v):
            return None if np.isnan(v) else float(v)
        offset = 0
        for i,length in enumerate(ns):
            live = First('veto',spec)
            for j in range(offset,offset+int(length)):
                start = perf_counter()
                result = live.push(rows[j],value(a[j]),value(b[j]))
                calls.append(1000.*(perf_counter()-start))
                if (result is not None)!=(j==where[i]):
                    raise ValueError('different first index')
                if result is not None:
                    if abs(result['estimate_m']-d[j])>1.e-6:
                        raise ValueError('different estimate')
                    break
            offset += int(length)
    return dict(panel=panel,seed=seed,histories=2*len(ns),claims=counts,calls=len(calls),
                p50_ms=float(np.median(calls)),p95_ms=float(np.percentile(calls,95)))


def benchmark():
    """Measure arrival-order replay with already available optical observations."""
    cases = [list(demo(k,f)) for k,f in ((44,'none'),(-44,'none'),(0,'none'),
                                        (0,'primary'),(0,'both'))]
    durations = []
    for _ in range(20):
        for events in cases:
            start = perf_counter()
            replay = Replay('DEMO')
            list(replay.run(events))
            durations.append(perf_counter()-start)
            if replay.pending:
                raise ValueError('undrained simulation')
    return dict(episodes=len(durations),events=20*sum(map(len,cases)),
                wall_s=sum(durations),p50_ms=float(1000*np.median(durations)),
                p95_ms=float(1000*np.percentile(durations,95)))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    a = p.parse_args()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    print(json.dumps(benchmark(),allow_nan=False),flush=True)
    for panel in study.PANELS:
        print(json.dumps(verify(a.root,panel,spec),allow_nan=False),flush=True)
