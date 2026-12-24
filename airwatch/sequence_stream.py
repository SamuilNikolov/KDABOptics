"""One 16 s event-time camera experiment with a first decision and optional later measurements."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines
from .epoch_bias import BiasMonitor
from .epoch_demo import load as clip,events,CLIPS,CASES
from .epoch_shift import EpochStream
from .sequence_data import observe,SCHEMA
from .sequence_fit import load
from .sequence_policy import rules
from .transfer_model import load as load_first
from .transfer_stream import DEFAULT,TransferStream

ROOT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/sequence'
POLICIES = ('first','twice','three','average','stable','mature','history','history_twice','invariant')


def export(models,cuts,dest):
    """Only model parameters and thresholds, no replay records."""
    selected = {k:models[k] for k in ('history','invariant')}
    data = dict(schema=SCHEMA,models=selected,cuts={k:cuts[k] for k in POLICIES})
    with dest.open('x',encoding='utf8') as f:
        json.dump(data,f,default=lambda a:a.tolist(),allow_nan=False,separators=(',',':'))
        f.write('\n')


def bundle(path=ROOT/'models.json'):
    models = load(path)
    cuts = json.loads(path.read_text(encoding='utf8'))['cuts']
    if set(cuts)!=set(POLICIES) or not all(np.isfinite(v) for v in cuts.values()):
        raise ValueError('invalid threshold set')
    return load_first(DEFAULT)['continuous'],models,cuts


class SequenceMonitor(BiasMonitor):
    def __init__(self,assets,policy):
        super().__init__()
        model,nets,cuts = assets
        if policy not in POLICIES:
            raise ValueError('unknown optical policy')
        self.policy,self.cut = policy,cuts[policy]
        self.ages = {}
        self.model = model
        self.nets = {k:net for k,net in nets.items() if policy.startswith(k)}
        self.recent = deque(maxlen=3)
        self.first_response = None

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['sequence'] = None
        if not row['change']:
            return row
        x = observe(self,row,self.ages)
        self.recent.append((now,x))
        t,values = zip(*self.recent)
        elapsed = np.r_[0.,np.round(np.diff(t),6)]
        options = rules(np.zeros(len(t),int),elapsed,np.asarray(values,'f'),self.model,self.nets)
        decision = next(d for name,d in options if name==self.policy)
        if decision.score[-1]<=self.cut:
            return row
        first = self.first_response
        if first is None:
            self.first_response = now,x[1]
            kind = 'first'
        elif (self.policy in ('first','history') and now-first[0]<=3.+1.e-7 and x[1]*first[1]>0.):
            kind = 'revision'
        else:
            kind = 'later'
        row['sequence'] = dict(policy=self.policy,kind=kind,motion_m=x[1],
                               estimate_m=float(decision.distance[-1]),
                               since_first_s=now-self.first_response[0],
                               clock_compatible=row['change']['clock_step_compatible'])
        return row


class SequenceStream(TransferStream):
    """Start a new instance for each target and independent trial."""
    def __init__(self,target,assets,policy='history'):
        EpochStream.__init__(self,target)
        self.monitor = SequenceMonitor(assets,policy)


def demo(assets,policy):
    for label in CLIPS:
        item = clip(label)
        for case in CASES:
            trial = SequenceStream('DEMO',assets,policy)
            out = []
            for row in trial.run(events(item,case)):
                a = row['sequence']
                if a and a['kind']!='later':
                    out.append(dict(kind=a['kind'],delay_s=round(row['decision_s']-item['start_s'],3),
                                    motion_m=round(a['motion_m'],2),estimate_m=round(a['estimate_m'],2)))
            yield dict(clip=label,case=case,imposed_m=CASES[case][1],responses=out)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--policy',choices=POLICIES,default='history')
    cli.add_argument('--demo',action='store_true')
    cli.add_argument('--events',type=Path)
    cli.add_argument('--id')
    args = cli.parse_args()
    assets = bundle()
    if args.demo:
        for r in demo(assets,args.policy):
            print(json.dumps(r,allow_nan=False))
    else:
        if not args.id:
            cli.error('expected target --id')
        with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as stream:
            for row in SequenceStream(args.id,assets,args.policy).run(lines(stream)):
                print(json.dumps(row,allow_nan=False),flush=True)
