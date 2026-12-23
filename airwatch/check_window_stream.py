"""Check the two portable camera streams and time position comparison after inference."""
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from .window_stream import stream,ArrivalQueue,lines,model

ROOT = Path(__file__).resolve().parents[1]/'docs/examples/synthetic_tracks'


def check(name,ident,b,events,repeats=10):
    elapsed = []
    last = None
    for _ in range(1+repeats):
        q = ArrivalQueue()
        start = perf_counter()
        data = list(stream(iter(events),q,ident,b))
        elapsed.append((perf_counter()-start)*1e3)
        if last is not None and data!=last:
            raise ValueError('different outputs on replay')
        last = data
    evaluated = [r for r in data if r['methods']]
    if (len(data)!=80 or len(evaluated)!=78 or data[-1]['status']!='end_of_recording'
            or sum(r['status']=='no_direction' for r in data)!=1):
        raise ValueError('unexpected release counts')
    lag = [r['decision_s']-r['t'] for r in evaluated if not r['simulated_flush']]
    if min(lag)<.5-1.e-8:
        raise ValueError('premature release')
    expected = {}
    if name=='squall' and b==12:
        expected = dict(nearest=(38,4.96,5.32016),trim2=(2,11.54,2.29963))
    for k in model.METHODS:
        alarms = [r for r in evaluated if r['methods'][k]['status']=='conditional_discrepancy']
        if k not in expected:
            if alarms:
                raise ValueError('unexpected indication')
            continue
        count,t,x = expected[k]
        if (len(alarms)!=count or abs(alarms[0]['decision_s']-events[0]['arrival_s']-t)>1.e-6
                or abs(alarms[0]['methods'][k]['lower_m']-x)>1.e-4):
            raise ValueError('changed conditional indication')
    print(name,b,'median ms',round(median(elapsed[1:]),2),'max ms',round(max(elapsed[1:]),2),
          'release seconds p50/p95',np.round(np.quantile(lag,[.5,.95]),4))


if __name__=='__main__':
    for name,ident in [('squall','S04'),('heavy','A')]:
        with (ROOT/(name+'.jsonl')).open(encoding='utf8') as f:
            events = list(lines(f))
        for b in model.NOISE:
            check(name,ident,b,events)
