"""Compare first backward decisions from counterfactual state-clock training."""
import argparse
import json
from pathlib import Path
import sys

from . import clock_transfer as model
from . import bridge_delay_stream as demos
from .arrival import lines
from .api_stream import Replay as APIReplay
from .clock_transfer_results import threshold


class First(demos.previous.First):
    def __init__(self,method='paired',budget='one_per_thousand',calibration='nominal',
                 *,training=None,**kwargs):
        if method not in model.SOURCES or budget not in model.BUDGETS:
            raise ValueError('invalid training source or budget')
        super().__init__(**kwargs)
        if training is None:
            training = model.validate(json.loads(model.MODEL.read_text()))
        self.training = training['weights'][method]
        self.cut = threshold(training,method,budget,calibration)
        self.method = method
        self.budget = budget
        self.mode = calibration

    def resolve(self,f):
        prior = super().resolve(f)
        score,point = model.predict(f,self.training)
        passed = bool(prior['direction']=='behind' and score[0]>self.cut)
        amount = float(point[0])
        # An inconsistent estimate cannot be presented as a backward distance.
        accepted = passed and amount< -10.
        return dict(direction='behind' if accepted else 'unresolved',
                    estimate_m=amount if accepted else None,
                    method=self.method,budget=self.budget,calibration=self.mode,
                    score=float(score[0]),cutoff=self.cut,screen_passed=passed,
                    candidate_m=amount,point_conflict=passed and not accepted,
                    prior_interval_m=prior['interval_m'],linked_fixes=len(self.history))


class Replay(APIReplay):
    def __init__(self,target,**kwargs):
        super().__init__(target)
        self.rule = First(**kwargs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float)
    src.add_argument('--events',type=Path)
    p.add_argument('--delay',type=float)
    p.add_argument('--id')
    p.add_argument('--method',choices=model.SOURCES,default='paired')
    p.add_argument('--budget',choices=model.BUDGETS,default=model.BUDGETS[0])
    p.add_argument('--calibration',choices=('nominal','worst'),default='nominal')
    a = p.parse_args()
    if a.events and (not a.id or a.delay is not None):
        p.error('use --id and omit --delay for recordings')
    replay = Replay(a.id if a.events else 'DEMO',method=a.method,budget=a.budget,
                    calibration=a.calibration)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False))
        if not replay.rule.issued:
            print(json.dumps(dict(kind='no_candidate',pending=len(replay.pending))))
    if a.demo is not None:
        emit(demos.demo(a.demo,.8 if a.delay is None else a.delay))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
