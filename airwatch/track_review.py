"""Inspect one short 1 Hz target history from local optical and report events."""
import argparse
from collections import Counter
import csv
from functools import lru_cache
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines,seconds
from .direction_floor import RULES,limits
from .epoch_demo import CLIPS,CASES
from .epoch_shift import EpochStream
from .forward_report import OBSERVABLE
from .position_stream import Adapter,tape
from .speed_gate import estimates,load
from .velocity_fit import fit
from .velocity_tapes import Capture,history

TABLE = Path(__file__).resolve().parents[1]/'docs/metrics/velocity/direction_floor.csv'


@lru_cache(maxsize=1)
def calibration():
    with TABLE.open(encoding='utf8') as f:
        rows = [r for r in csv.DictReader(f) if r['case']=='joint' and float(r['alpha'])==.01]
    cuts = {r['method']:float(r['cut']) for r in rows}
    if len(rows)!=len(RULES) or set(cuts)!=set(RULES) or not all(0.<=v<100. for v in cuts.values()):
        raise ValueError('inconsistent directional limits')
    return cuts


def evidence(agent):
    """Recreate the observable column layout and precision of the Forward study."""
    first,last = agent.initial,agent.results[-1]
    values,info = fit(first,last,history(agent))
    measurements = dict(speed=first['speed'],z=first['z'],scatter=first['scatter'],
        sigma=last['sigma_m'],n=last['n'],time=last['available_s']-first['decision'],
        velocity=info['velocity'],optical_mps=info['optical'],information=info['information'],
        joint=info['joint'],consensus=info['consensus'],**values)
    if set(measurements)!=set(OBSERVABLE):
        raise ValueError('unexpected evidence schema')
    return {k:np.array([v],dtype='<f4').astype(float) for k,v in measurements.items()}


def snapshot(agent,gate,emitted):
    x = evidence(agent)
    raw = float(x['raw'][0])
    corrected = float(estimates(x,gate)['cautious'][0])
    return dict(decision_s=agent.results[-1]['available_s'],emitted_s=emitted,
                raw_m=raw,adjusted_m=corrected,velocity_adjusted=raw!=corrected,
                speed_mps=float(x['speed'][0]),error_scale_m=float(x['sigma'][0]),
                apparent_clock_change_ms=-1000.*raw/float(x['speed'][0]),
                updates=int(x['n'][0]),image_speed_support=bool(x['information'][0]>0.))


class Review:
    """One short episode and one target. Feed in local delivery order."""
    def __init__(self,target,timing='keyed'):
        if timing not in ('keyed','reported'):
            raise ValueError('unknown timing mode')
        self.reader = EpochStream(target)
        self.agent = self.reader.monitor = Capture()
        self.target,self.timing = target,timing
        self.adapter = Adapter(target,'key_carry') if timing=='keyed' else None
        self.emitted = {}
        self.gate = load()
        self.now = self.first_time = None
        self.first = self.latest = self.final = None
        self.stats = Counter()

    def _deliver(self,event):
        for row in self.reader.run([event]):
            self.stats['released'] += 1
            if 'track' in row:
                self.stats['linked'] += 1
            if row.get('revision') is not None:
                self.latest = snapshot(self.agent,self.gate,self.now)
                if self.first is None:
                    self.first = self._with_limit(self.latest)
                    yield dict(kind='initial',**self.first)

    def _with_limit(self,point):
        # Only the keyed comparison has a matched synthetic calibration.
        lower = None
        if self.adapter is not None and not self.stats['reused']:
            x = evidence(self.agent)
            lower = float(limits(x,calibration(),self.gate)['adaptive'][0]) or 0.
        return dict(point,signed_lower_m=lower)

    def _unique(self,token,now):
        self.emitted = {k:t for k,t in self.emitted.items() if now-t<=6.}
        if token in self.emitted:
            self.stats['reused'] += 1
            return False
        self.emitted[token] = now
        return True

    def _finish(self,inclusive):
        if self.first is None or self.final is not None:
            return
        due = self.first['decision_s']+3.5
        if self.now>due or (inclusive and self.now==due):
            self.final = dict(self._with_limit(self.latest),horizon_s=due,
                              published_s=self.now,carried=self.latest['decision_s']<due)
            yield dict(kind='revision',**self.final)

    def push(self,event):
        now = seconds(event['arrival_s'])
        if self.now is not None and now<self.now:
            raise ValueError('expected delivery order')
        self.now = now
        if self.first_time is None:
            self.first_time = now
        # Expire due work before delivering a later report or exposure.
        while self.reader.pending:
            due = self.reader.pending[min(self.reader.pending)].due
            if due>=now:
                break
            yield from self._deliver(dict(kind='tick',arrival_s=due))
        yield from self._finish(False)
        kind = event['kind']
        payload = event.get('data',{})
        own = payload.get('id')==self.target
        token = payload.get('position_token')
        if own and kind=='report':
            self.stats['snapshots'] += 1
        if self.adapter:
            if own and kind in ('position_receipt','report') and token is None:
                raise ValueError('keyed mode requires position tokens')
            for joined in self.adapter.run([event]):
                if joined['kind']=='report':
                    if not self._unique(token,now):
                        continue
                    self.stats['direct' if joined['timing']['direct'] else 'carried'] += 1
                yield from self._deliver(joined)
        elif kind!='position_receipt':
            yield from self._deliver(event)
        if kind=='tick':
            yield from self._finish(True)

    def status(self):
        valid = self.reader.latest_valid
        age = self.now-valid if valid is not None else None
        health = 'no_valid_fix' if age is None else 'stale' if age>2.25 else 'recent'
        if self.first is not None:
            state = 'response'
        elif not self.stats['released']:
            state = 'no_released_reports'
        elif not self.stats['linked']:
            state = 'no_camera_link'
        else:
            state = 'no_accepted_change'
        return dict(kind='summary',target=self.target,timing=self.timing,state=state,
                    final_available=self.final is not None,health=health,last_fix_age_s=age,
                    pending=len(self.reader.pending),counts=dict(self.stats),
                    accepted_frames=self.reader.counts['frame_accepted'],
                    elapsed_s=0. if self.now is None else self.now-self.first_time)

    def run(self,events):
        for event in events:
            yield from self.push(event)
        yield self.status()


def examples(timing):
    print('Synthetic 1 Hz replay    Signed metres, positive ahead')
    print('Clip      Case              Truth   First  Latest   Lower  State')
    for label in CLIPS:
        for case,(_,truth) in CASES.items():
            r = Review('DEMO',timing)
            list(r.run(tape(label,case)))
            def value(item,key):
                return f'{item[key]:7.2f}' if item and item.get(key) is not None else '      -'
            print(f'{label:9} {case:16} {truth:6.1f} {value(r.first,"adjusted_m")} '
                  f'{value(r.final,"adjusted_m")} {value(r.final,"signed_lower_m")}  {r.status()["state"]}')
    if timing=='keyed':
        print('Lower is a synthetic directional limit. Zero leaves direction unresolved.')
    else:
        print('No directional limit was calibrated for reported timing alone.')
    print('A missing response does not establish agreement. No cause is inferred.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group()
    src.add_argument('--demo',nargs=2,metavar=('CLIP','CASE'))
    src.add_argument('--events',type=Path,help='local JSONL file, or - for stdin')
    p.add_argument('--timing',choices=('keyed','reported'),default='keyed')
    p.add_argument('--id')
    a = p.parse_args()
    if a.demo and (a.demo[0] not in CLIPS or a.demo[1] not in CASES):
        p.error('choose airbus or diamond and one of '+', '.join(CASES))
    if a.events and not a.id:
        p.error('specify --id for local inputs')
    if not a.events and not a.demo:
        examples(a.timing)
        return
    monitor = Review('DEMO' if a.demo else a.id,a.timing)
    def emit(events):
        for row in monitor.run(events):
            print(json.dumps(row,allow_nan=False),flush=True)
    if a.demo:
        emit(tape(*a.demo))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))


if __name__=='__main__':
    main()
