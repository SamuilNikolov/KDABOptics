"""Offline keyed 1 Hz API replay with a nominal 2 Hz position receiver."""
import argparse
from collections import deque
import json
from pathlib import Path

import numpy as np

from .arrival import lines,seconds
from .epoch_shift import EpochStream
from .position_stream import Adapter
from .ray_path import PathMonitor
from .receipt_switch import delivered,FIELDS
from .receipt_switch_policy import pick,evidence,RULES,SCANS
from .receipt_switch_trials import estimates
from .scan_transfer_results import frozen

CALIBRATION = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/receipt_switch.json'


def check(spec):
    w = spec['model']
    for key in ('mean','sd','coef'):
        v = np.asarray(w[key],float)
        if v.shape!=(11,) or not np.isfinite(v).all() or (key=='sd' and (v<=0.).any()):
            raise ValueError('invalid timing coefficients')
    if not np.isfinite(float(w['intercept'])) or not all(
            np.isfinite(float(spec['cuts'][k])) for k in RULES):
        raise ValueError('nonfinite timing calibration')
    return spec


class Switched(PathMonitor):
    def __init__(self,spec,rule='joint',mode='both'):
        super().__init__()
        if rule not in RULES or mode not in SCANS:
            raise ValueError('unsupported switch')
        self.scan = frozen()
        self.spec,self.rule,self.mode = check(spec),rule,mode
        self.receipts = deque(maxlen=256)

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        values = estimates(row,self,self.scan)
        row['selected'] = None
        if any(values):
            stats = delivered(self.receipts,now)
            timing = np.array([[stats[k] for k in FIELDS]],dtype='<f4')
            bank = pick(timing,np.asarray([values],dtype='<f4'),self.spec)
            value = float(bank[self.rule+'_'+self.mode][0])
            if value:
                level = float(evidence(timing,self.spec['model'])[self.rule][0])
                cut = self.spec['cuts'][self.rule]
                row['selected'] = dict(along_m=value,rule=self.rule,score=level,threshold=cut,
                                       source=self.mode if level>cut else 'reference')
        return row


def replay(events,target,spec,rule='joint',mode='both'):
    """First response only. Run exact pending deadlines before later input."""
    reader = EpochStream(target)
    agent = reader.monitor = Switched(spec,rule,mode)
    adapter = Adapter(target,'key_carry')
    emitted = {}
    for event in events:
        now = seconds(event['arrival_s'])
        while reader.pending:
            due = reader.pending[min(reader.pending)].due
            if due>=now:
                break
            for row in reader.run([dict(kind='tick',arrival_s=due)]):
                if row['selected']:
                    return dict(decision_s=row['decision_s'],emitted_s=now,**row['selected'])
        payload = event.get('data',{})
        own = payload.get('id')==target
        token = payload.get('position_token')
        if own and event['kind'] in ('position_receipt','report') and token is None:
            raise ValueError('opaque position token required')
        joined = list(adapter.run([event]))
        if own and event['kind']=='position_receipt':
            agent.receipts.append((now,seconds(payload['capture_s'])))
        for item in joined:
            if item['kind']=='report':
                emitted = {k:t for k,t in emitted.items() if now-t<=6.}
                if token in emitted:
                    continue
                emitted[token] = now
            for row in reader.run([item]):
                if row['selected']:
                    return dict(decision_s=row['decision_s'],emitted_s=now,**row['selected'])
    return None


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,required=True)
    p.add_argument('--id',required=True)
    p.add_argument('--rule',choices=RULES,default='joint')
    p.add_argument('--mode',choices=SCANS,default='both')
    p.add_argument('--model',type=Path,default=CALIBRATION)
    a = p.parse_args()
    spec = json.loads(a.model.read_text(encoding='utf8'))
    with a.events.open(encoding='utf-8-sig') as f:
        result = replay(lines(f),a.id,spec,a.rule,a.mode)
    print(json.dumps(dict(first_response=result),allow_nan=False))
