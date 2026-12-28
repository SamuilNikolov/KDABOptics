"""Opt-in wall timings for one camera's analyzer, with no global patches."""
from collections import Counter
from time import perf_counter

import numpy as np

STAGES=('search','associate','primary','backup','gates','other')


class StageTimer:
    """Instrument non-overlapping calls on one prepared, stationary tracker."""

    def __init__(self,tracker):
        self.engine=tracker.engine
        self.values=Counter()
        if self.engine is None:
            raise ValueError('prepare a camera before profiling')
        self.wrap(self.engine.search,'detect','search')
        self.wrap(self.engine.tracker,'step','associate')
        self.wrap(self.engine,'_describe',None)
        self.wrap(self.engine,'_filter','gates')

    def wrap(self,obj,name,label):
        fn=getattr(obj,name)
        def measure(*args,**kwargs):
            key=label
            if key is None:
                key='primary' if args[0] is self.engine.primary else 'backup'
            tic=perf_counter()
            out=fn(*args,**kwargs)
            self.values[key]+=1000.*(perf_counter()-tic)
            return out
        setattr(obj,name,measure)

    def finish(self,tracker):
        if tracker.engine is not self.engine:
            raise ValueError('tracker changed during measurement')
        self.values['other']=tracker.cost-sum(self.values.values())
        out=[self.values[k] for k in STAGES]
        self.values.clear()
        if not np.isfinite(out).all() or min(out)<-1.e-5:
            raise ValueError('overlapping or invalid timings')
        return out


def average(data):
    """Pool eye-level timings separately from the concurrent critical path."""
    values=np.asarray([r['stages'] for r in data['samples']],float)
    if (values.shape!=(data['summary']['frames'],2,len(STAGES)) or
            not np.isfinite(values).all() or values.min()<-1.e-5):
        raise ValueError('missing or invalid stage records')
    out={k+'_ms':round(float(v),3) for k,v in zip(STAGES,values.mean((0,1)),strict=True)}
    critical=values.sum(-1).max(-1)
    return dict(**out,slower_mean_ms=round(float(critical.mean()),3),
                slower_p95_ms=round(float(np.percentile(critical,95)),3))
