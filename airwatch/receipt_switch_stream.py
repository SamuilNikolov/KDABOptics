"""Offline keyed 1 Hz API replay with a nominal 2 Hz position receiver."""
import argparse
from collections import deque
import json
from pathlib import Path

import numpy as np

from .arrival import lines,seconds
from .epoch_shift import EpochStream
from . import phase
from .phase_trials import intervals
from .position_stream import Adapter
from .ray_path import PathMonitor
from .receipt_switch import delivered,FIELDS
from .receipt_switch_policy import evidence,RULES,SCANS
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
    def __init__(self,spec,rule='joint',mode='both',clock='original'):
        super().__init__()
        if clock not in ('original','phase') or mode not in SCANS:
            raise ValueError('unsupported clock or optical screen')
        if rule not in (RULES if clock=='original' else phase.RULES):
            raise ValueError('unsupported switch')
        self.scan = frozen()
        self.spec = check(spec) if clock=='original' else phase.check(spec)
        self.rule,self.mode,self.clock = rule,mode,clock
        self.receipts = deque(maxlen=256)

    def level(self,now):
        if self.clock=='phase':
            _,gaps = intervals(self.receipts,now)
            stats = phase.features(gaps[None,:])
            score = phase.evidence(stats,self.spec['model'])[self.rule][0]
            return float(score) if np.isfinite(score) else None
        stats = delivered(self.receipts,now)
        timing = np.array([[stats[k] for k in FIELDS]],dtype='<f4')
        return float(evidence(timing,self.spec['model'])[self.rule][0])

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        values = estimates(row,self,self.scan)
        row['selected'] = None
        if any(values):
            level = self.level(now)
            cut = self.spec['cuts'][self.rule]
            source = self.mode if level is not None and level>cut else 'reference'
            value = float(np.float32(values[('reference',*SCANS).index(source)]))
            if value:
                row['selected'] = dict(along_m=value,rule=self.rule,score=level,threshold=cut,
                                       source=source)
        return row


def replay(events,target,spec,rule='joint',mode='both',clock='original'):
    return keyed(events,target,Switched(spec,rule,mode,clock))


def keyed(events,target,agent):
    """First response only. Run exact pending deadlines before later input."""
    reader = EpochStream(target)
    reader.monitor = agent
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
        if own and event['kind']=='position_receipt' and hasattr(agent,'receipts'):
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
    p.add_argument('--clock',choices=('original','phase'),default='original')
    p.add_argument('--rule',choices=sorted(set(RULES+phase.RULES)))
    p.add_argument('--mode',choices=SCANS,default='both')
    p.add_argument('--model',type=Path)
    a = p.parse_args()
    path = a.model or (CALIBRATION if a.clock=='original' else phase.MODEL)
    rule = a.rule or ('joint' if a.clock=='original' else 'reset')
    spec = json.loads(path.read_text(encoding='utf8'))
    with a.events.open(encoding='utf-8-sig') as f:
        result = replay(lines(f),a.id,spec,rule,a.mode,a.clock)
    print(json.dumps(dict(first_response=result),allow_nan=False))
