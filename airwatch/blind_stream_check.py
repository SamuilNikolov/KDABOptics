"""Check incremental first claims against batch scores on the first held seed."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import blind_first as f
from . import blind_stream as stream


def verify(root,panel):
    study,folder = f.PANELS[panel]
    role,seed,_ = study.SETS['test']
    if json.loads((root/folder/'design.json').read_text())!=study.plan():
        raise ValueError('archive definition changed')
    ns,data = study.anchor.unpack(root/folder/(str(seed)+'.gz'),seed,role)
    start = len(study.anchor.META)
    end = start+len(stream.FIELDS)
    rows = data[:,start:end]
    x = data[:,end:].reshape(-1,len(stream.POLICIES),len(stream.FEATURES))
    obs = f.first(f.band.inputs(rows,x,ns.astype(int)),ns,f.band.base.targets(data[:,:start]))
    lo,mid,hi = f.intervals(obs,'conditional',{'conditional':[stream.settings()]})
    count = first = 0
    delta = 0.
    durations = []
    for j,n in enumerate(ns):
        live = stream.First()
        for row in rows[first:first+int(n)]:
            start_time = perf_counter()
            result = live.push(row)
            durations.append(1000.*(perf_counter()-start_time))
            if result is not None:
                if count>=len(mid) or obs['indices'][count]!=j:
                    raise ValueError('different first claim')
                target = [obs['floor'][count],mid[count],lo[count],hi[count]]
                found = [result['trigger_m'],result['median_m'],*result['interval_m']]
                delta = max(delta,float(np.max(abs(np.subtract(found,target)))))
                count += 1
                break
        first += int(n)
    if not count or count!=len(mid) or delta>1.e-5:
        raise ValueError('unverified first-claim replay')
    return dict(panel=panel,seed=seed,histories=len(ns),issued=count,max_delta_m=delta,
                calls=len(durations),p95_ms=float(np.percentile(durations,95)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args = parser.parse_args()
    for panel in f.PANELS:
        print(json.dumps(verify(args.root,panel),allow_nan=False))
