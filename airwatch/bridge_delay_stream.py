"""Short, offline optical replays with an additional hidden-delay guard."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from . import bridge_delay as model
from . import bridge_range_stream as previous
from .api_stream import Replay as APIReplay
from .arrival import lines

DEFAULT = 'both'
BUDGET = 'one_per_thousand'


class First(previous.First):
    def __init__(self,method=DEFAULT,budget=BUDGET,*,delay=None,**kwargs):
        if method not in model.METHODS or budget not in model.BUDGETS:
            raise ValueError('unknown delay score or control budget')
        super().__init__(**kwargs)
        self.method = method
        self.budget = budget
        self.delay = model.validate(json.loads(model.MODEL.read_text())) if delay is None else delay

    def resolve(self,f):
        raw = super().resolve(f)
        scores,points = model.predict(f,self.delay['fit'])
        score = float(scores[self.method][0])
        cut = self.delay['cuts'][self.method][self.budget]
        prior = raw['direction']
        if score<=cut:
            raw['direction'] = 'unresolved'
        # The previous interval is descriptive, even when the guard withholds.
        raw['prior_interval_m'] = raw.pop('interval_m')
        raw['prior_direction'] = prior
        raw['candidate_m'] = raw['estimate_m']
        if raw['direction']=='unresolved':
            raw['estimate_m'] = None
        raw['guard'] = dict(method=self.method,budget=self.budget,score=score,
                            cutoff=cut,passed=score>cut)
        raw['delay_alternatives_m'] = {k:float(v[0]) for k,v in points.items()}
        return raw


class Replay(APIReplay):
    def __init__(self,target,method=DEFAULT,budget=BUDGET):
        super().__init__(target)
        self.rule = First(method,budget)


def demo(amount,delay):
    """Delay the constant-velocity payload without changing exposure or arrival."""
    from sitegeo import enu,llh
    if not np.isfinite(delay) or not 0.<=delay<=6.:
        raise ValueError('choose 0 to 6 seconds of extra delay')
    for event in previous.demo(amount,0.):
        if event['kind']=='report' and event['data']['position_t']>=7.:
            data = event['data']
            p = enu(data['lon'],data['lat'],data['h'])
            p -= delay*np.asarray(data['velocity_enu_mps'])
            data['lon'],data['lat'],data['h'] = llh(p).tolist()
        yield event


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float,help='additional processing seconds in the demo')
    p.add_argument('--id')
    p.add_argument('--method',choices=model.METHODS,default=DEFAULT)
    p.add_argument('--budget',choices=model.BUDGETS,default=BUDGET)
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('supply --id and omit --delay for recorded observations')
    replay = Replay(a.id if a.events else 'DEMO',a.method,a.budget)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
