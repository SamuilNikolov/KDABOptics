"""Profile local event processing and verify sequential versus archived decisions."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from . import tag_adapt as adapt
from . import tag_transfer_trials as trial
from .tag_stream import Replay,demo,Prefix


def benchmark(repeats=20):
    """Time delivery of precomputed rays and reports. Skip setup and one warmup."""
    if type(repeats)!=int or not 1<=repeats<=100:
        raise ValueError('choose 1–100 repetitions')
    inputs = [demo(v) for v in (0.,55.,-55.,25.)]
    elapsed,latencies = [],[]
    events = claims = 0
    for i in range(-1,repeats*len(inputs)):
        stream = Replay('DEMO')
        rows = inputs[max(i,0)%len(inputs)]
        out = []
        start = perf_counter()
        for event in rows:
            t = perf_counter()
            results = list(stream.run([event]))
            dt = perf_counter()-t
            if results and i>=0:
                latencies.append(dt*1000.)
            out.extend(results)
        total = perf_counter()-start
        if i>=0:
            elapsed.append(total)
            events += len(rows)
            claims += sum(a['estimate_m'] is not None for a in out)
    if len(latencies)!=len(elapsed)*16:
        raise ValueError('missing synthetic releases')
    return dict(replays=len(elapsed),events=events,releases=len(latencies),claims=claims,
                simulated_s=16*len(elapsed),elapsed_s=sum(elapsed),
                **{'p'+str(k)+'_ms':float(np.percentile(latencies,k)) for k in (50,95,99)})


def parity(folder):
    """One complete seed, with control and shifted arms from all ten clips."""
    if json.loads((folder/'design.json').read_text())!=trial.plan():
        raise ValueError('archive definition changed')
    role,first,_ = trial.SETS['test']
    ns,data = trial.anchor.unpack(folder/f'{first}.gz',first,role)
    cols = len(trial.anchor.META)
    end = cols+len(trial.FIELDS)
    rows = data[:,cols:end]
    x = data[:,end:].reshape(-1,len(trial.POLICIES),len(trial.FEATURES))
    q = adapt.prepare(rows,x,ns.astype(int))
    spec = adapt.validate(json.loads(adapt.MODEL.read_text()))
    expected = adapt.apply(q,spec,'common')['adaptive']
    i = active = claimed = 0
    error = 0.
    for n in ns:
        live = Prefix(spec=spec)
        for _ in range(int(n)):
            current = live.push(rows[i])
            if bool(q['active'][i])!=(current is not None):
                raise ValueError('different eligibility')
            if current is not None:
                active += 1
                error = max(error,abs(current['signed_lower_m']-expected[i]))
                sent = abs(expected[i])>10.
                if (current['estimate_m'] is not None)!=sent:
                    raise ValueError('different alert decision')
                if sent:
                    claimed += 1
                    d = expected[i]
                    point = np.sign(d)*max(abs(d),np.sign(d)*q['v']['point'][i])
                    error = max(error,abs(current['estimate_m']-point))
            i += 1
    if i!=len(rows) or not claimed or error>1.e-5:
        raise ValueError('unverified replay')
    return dict(seed=first,tracks=len(ns),rows=i,active=active,claimed=claimed,
                max_delta_m=error)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path)
    p.add_argument('--repeats',type=int,default=20)
    a = p.parse_args()
    print(json.dumps(benchmark(a.repeats),allow_nan=False))
    if a.folder:
        print(json.dumps(parity(a.folder),allow_nan=False))
