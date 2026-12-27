"""Compare streaming and archived lower limits on a bounded local sample."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import time

import numpy as np

from . import anchor_trials as study
from .anchor_floor import LEVELS,METHODS,components,lower,pack
from .anchor_stream import Current
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS


def compare(folder,until):
    if json.loads((folder/'design.json').read_text())!=study.plan():
        raise ValueError('unexpected archive')
    start = time.monotonic()
    role,first,_ = study.SETS['test']
    samples = []
    histories = evaluated = mismatches = crossings = 0
    error = 0.
    engine = Current()
    def stop():
        return time.time()>=until or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
    for seed in range(first,first+12):
        if stop():
            raise InterruptedError('audit stopped')
        ns,a = study.unpack(folder/f'{seed}.gz',seed,role)
        k = len(study.META)+len(FIELDS)
        rows = a[:,len(study.META):k]
        x = a[:,k:].reshape(-1,len(POLICIES),len(FEATURES))
        q = pack(rows,x,ns)
        bank = components(q,engine.spec['weights'])
        active = np.column_stack([bank[k][-1] for k in METHODS])
        expected = np.column_stack([lower(bank[key],cut) for key in METHODS
                                    for cut in engine.spec['cuts'][key]])
        offset = 0
        for length in ns:
            engine.history.clear()
            histories += 1
            if histories%48==0 and stop():
                raise InterruptedError('audit stopped')
            for i in range(offset,offset+length):
                tick = time.perf_counter()
                observed = engine.push(rows[i])
                samples.append(1000.*(time.perf_counter()-tick))
                if observed is None:
                    mismatches += int(active[i].any())
                    continue
                evaluated += 1
                limit = np.array([observed['limits'][k][j] for k in METHODS for j in range(len(LEVELS))])
                delta = float(np.max(abs(expected[i]-limit)))
                error = max(error,delta)
                flags = [observed['active'][k] for k in METHODS]
                mismatches += int(delta>1.e-6 or not np.array_equal(flags,active[i]))
                for t in (0.,10.,25.):
                    crossings += int(np.sum((abs(expected[i])>t)!=(abs(limit)>t)))
            offset += int(length)
        if offset!=len(rows):
            raise ValueError('different row count')
    return dict(histories=histories,rows=len(samples),eligible=evaluated,
                max_error_m=error,mismatches=mismatches,crossing_mismatches=crossings,
                ms_p50_p95_p99=np.percentile(samples,[50,95,99]).tolist(),
                elapsed_s=time.monotonic()-start)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    report = compare(a.folder,a.until.timestamp())
    print(json.dumps(report,allow_nan=False))
    if report['mismatches'] or report['crossing_mismatches']:
        raise SystemExit(1)
