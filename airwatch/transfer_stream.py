"""Replay one synthetic target through the learned 1 Hz camera check using NumPy."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_bias import BiasMonitor
from .epoch_demo import load as clip,events,CLIPS,CASES
from .epoch_shift import EpochStream
from .latency_bank import features
from .transfer_model import load,decisions

DEFAULT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/transfer/camera.json'


class CameraScore(BiasMonitor):
    def __init__(self,model):
        super().__init__()
        if not model.get('pad_m',-1.)>=0 or model['kind']!='neural':
            raise ValueError('expected a calibrated candidate network')
        self.model = model
        self.ages = {}

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        m = row['change']
        row.update(transfer_response=False,transfer_interval_m=None,transfer_estimate_m=None,
                   transfer_excludes_zero=False)
        if not m or abs(m['z'])<2.5:
            return row
        x = features(self,row,self.ages)
        _,supported,interval = decisions([x],self.model)
        if supported[0]:
            low,estimate,high = map(float,interval[0])
            low -= self.model['pad_m']
            high += self.model['pad_m']
            row.update(transfer_response=True,transfer_estimate_m=estimate,
                       transfer_interval_m=[low,high],transfer_excludes_zero=low>0. or high<0.)
        return row


class TransferStream(EpochStream):
    def __init__(self,target,model):
        super().__init__(target)
        self.monitor = CameraScore(model)

    def queue(self,fix):
        super().queue(fix)
        # A later copy may have a different snapshot. Keep the accepted one's age.
        m = self.monitor
        alive = set(self.pending) | {f.t for f,_,_ in m.buffer}
        m.ages = {t:d for t,d in m.ages.items() if t in alive}
        if self.pending.get(fix.t) is fix:
            m.ages[fix.t] = self.snapshot-fix.t

    def run(self,source):
        def remember():
            for e in source:
                if e['kind']=='report' and e['data']['id']==self.target:
                    self.snapshot = seconds(e['data']['t'])
                yield e
        yield from super().run(remember())


def demo(model):
    for name in CLIPS:
        for case in CASES:
            stream = TransferStream('DEMO',model)
            data = clip(name)
            out = list(stream.run(events(data,case)))
            first = next((r for r in out if r['transfer_response']),None)
            result = dict(clip=name,case=case,imposed_m=CASES[case][1],response=bool(first))
            if first:
                result.update(time_s=round(first['decision_s']-data['start_s'],2),
                              estimate_m=round(first['transfer_estimate_m'],2),
                              interval_m=[round(x,2) for x in first['transfer_interval_m']],
                              excludes_zero=first['transfer_excludes_zero'])
            yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models',type=Path,default=DEFAULT)
    p.add_argument('--model',default='continuous')
    p.add_argument('--demo',action='store_true')
    p.add_argument('--events',type=Path)
    p.add_argument('--id')
    args = p.parse_args()
    models = load(args.models)
    if args.model not in models:
        p.error('missing model')
    m = models[args.model]
    if args.demo:
        for r in demo(m):
            print(json.dumps(r,allow_nan=False))
    else:
        if not args.id:
            p.error('expected a target --id')
        with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
            for row in TransferStream(args.id,m).run(lines(src)):
                print(json.dumps(row,allow_nan=False),flush=True)
