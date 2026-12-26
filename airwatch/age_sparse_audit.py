"""Time the sparse online diagnostic and reconcile against full replay scores."""
import argparse
from datetime import datetime
from pathlib import Path
from time import perf_counter_ns,time

import numpy as np

from .age_evidence import KEYS
from .age_evidence_cache import load
from .age_replication import read
from .age_sparse import diagnose
from .receiver_results import save


def compare(folder,stop):
    evidence = iter(load(folder/'evidence_replicate.gz','replicate'))
    for r in read(folder/'Replication','replicate'):
        if stop():
            raise TimeoutError('stopped before next trial')
        for j,h in ((0,0.),(2,3.5)):
            cache = next(evidence)
            fields = ('name','seed','direction','case')
            if h!=cache['horizon'] or any(r[k]!=cache[k] for k in fields):
                raise ValueError('different history')
            for key,event in r['events'].items():
                original = cache['observed'][key]
                if not event:
                    if original is not None:
                        raise ValueError('unexpected cached event')
                    continue
                if original is None or not original['linked']:
                    raise ValueError('no independent angular reference')
                args = event['first'],event['updates'][j],event['audit']
                start = perf_counter_ns()
                result = diagnose(*args)
                elapsed = (perf_counter_ns()-start)/1.e6
                if result['status']!='scored':
                    yield h,None
                    continue
                errors = []
                for field,ref in [('constant_margin','rays_sparse'),('flexible_margin','rays_spline_sparse')]:
                    expected = original['scores'][KEYS.index(ref)]
                    errors.append(abs(result[field]-expected))
                    if (result[field]>1.e-7)!=(expected>1.e-7):
                        raise ValueError('different hypothesis preference')
                yield h,(elapsed,result['bearings'],*errors)
    if next(evidence,None) is not None:
        raise ValueError('unconsumed history')


def summary(measurements):
    data = list(measurements)
    for h in (0.,3.5):
        rows = [r for horizon,r in data if horizon==h]
        ok = [r for r in rows if r is not None]
        if not ok:
            raise ValueError('no observable samples')
        ms,n,linear,flexible = np.asarray(ok).T
        yield dict(horizon_s=h,events=len(rows),scored=len(ok),bearings=int(n.sum()),
                   median_ms=round(float(np.median(ms)),5),p95_ms=round(float(np.quantile(ms,.95)),5),
                   max_constant_difference=float(linear.max()),max_flexible_difference=float(flexible.max()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time()<=36000.:
        parser.error('choose a UTC deadline within ten hours')
    def stop():
        return time()>=args.until.timestamp() or (args.folder/'STOP').exists()
    save(args.out,summary(compare(args.folder,stop)))
