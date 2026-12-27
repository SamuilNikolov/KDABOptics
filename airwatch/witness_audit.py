"""Offline timestamp provenance and delivery checks for one image-session episode."""
import argparse
from collections import Counter
import json
import math
import sys

from . import image_session

SOURCES = ('independent_state','report','api','receipt','unknown')
REASONS = ('missing','declared_unusable','late','future','not_independent','comparable')
DIAGNOSTICS = ('equals_declared','equals_api','equals_release','sample_repeated','sample_retreat',
               'witness_repeated','witness_retreat','long_gap','steps','jumps')


def seconds(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError('expected finite timestamp')
    if abs(value)>1.e6:
        raise ValueError('use local clip seconds')
    return float(value)


class WitnessAudit:
    """Clock labels are supplied claims, not verification of measurement provenance."""
    def __init__(self):
        self.reader = image_session.Audit()
        self.sources = Counter()
        self.status = dict.fromkeys(REASONS,0)
        self.flags = dict.fromkeys(DIAGNOSTICS,0)
        self.previous = None
        self.offsets = []
        self.steps = []
        self.late = []
        self.run = self.longest = 0

    def add(self,event):
        if not isinstance(event,dict):
            raise ValueError('expected an event')
        if 'arrival' in event:
            if set(event)!={'arrival','t','objects'}:
                raise ValueError('unexpected frame fields')
            seconds(event['arrival'])
            seconds(event['t'])
            self.reader.frame(**event)
            return
        event = dict(event)
        witness = event.pop('witness',None)
        required = {'api','release','sample','point','velocity'}
        if set(event) not in (required,required|{'time_source'}):
            raise ValueError('unexpected report fields')
        release = seconds(event['release'])
        api = seconds(event['api'])
        sample = event['sample']
        if sample is not None:
            seconds(sample)
        if witness is not None:
            if not isinstance(witness,dict) or set(witness)!={'sample','arrival','source'}:
                raise ValueError('expected witness sample, arrival and source')
            source = witness['source']
            if source not in SOURCES:
                raise ValueError('unknown witness provenance')
            when,received = seconds(witness['sample']),seconds(witness['arrival'])
            if received<0:
                raise ValueError('negative arrival')
        # Only the original event enters the unchanged visual pipeline.
        self.reader.report(**event)
        if witness is None:
            reason = 'missing'
        else:
            self.sources[source] += 1
            if sample is None or event.get('time_source')!='position' or sample>api:
                reason = 'declared_unusable'
            elif received>release:
                reason = 'late'
                self.late.append(received-release)
            elif when>received:
                reason = 'future'
            elif source!='independent_state':
                reason = 'not_independent'
            else:
                reason = 'comparable'
                self.flags['equals_declared'] += int(when==sample)
                self.flags['equals_api'] += int(when==api)
                self.flags['equals_release'] += int(when==release)
                self.observe(release,sample,when)
        self.status[reason] += 1
        if reason!='comparable':
            self.previous = None
            self.run = 0

    def observe(self,release,sample,when):
        offset = sample-when
        self.offsets.append(offset)
        if self.previous is not None:
            prior,old,witness = self.previous
            changes = dict(sample_repeated=sample==old,sample_retreat=sample<old,
                           witness_repeated=when==witness,witness_retreat=when<witness,
                           long_gap=release-prior>2.)
            for key,value in changes.items():
                self.flags[key] += int(value)
            if any(changes.values()):
                self.run = 0
            else:
                difference = offset-(old-witness)
                self.steps.append(abs(difference))
                self.flags['steps'] += 1
                self.flags['jumps'] += int(abs(difference)>=.25-1.e-12)
        self.run += 1
        self.longest = max(self.longest,self.run)
        self.previous = (release,sample,when)

    def summary(self):
        n = self.status['comparable']
        if not n:
            state = 'no_comparable_stamps'
        elif self.flags['equals_declared']==n:
            state = 'all_equal_check_source'
        elif self.flags['jumps']:
            state = 'offset_change_review'
        elif self.longest<4:
            state = 'short_or_broken_run'
        else:
            state = 'manual_provenance_check'
        return dict(image_session=self.reader.summary(),
                    witness=dict(status=state,reports=sum(self.status.values()),
                    reasons=dict(self.status),sources=dict(self.sources),diagnostics=dict(self.flags),
                    longest_run=self.longest,declared_minus_witness_s=image_session.distribution(self.offsets),
                    absolute_step_s=image_session.distribution(self.steps),
                    late_by_s=image_session.distribution(self.late)))


def audit(events):
    reader = WitnessAudit()
    for event in events:
        reader.add(event)
    return reader.summary()


def demo(mode):
    index = 0
    for event in image_session.stream.demo(0.,'position','crossing'):
        if 'release' not in event:
            yield event
            continue
        witness = dict(sample=event['sample'],arrival=event['release'],source='independent_state')
        if mode=='jump':
            witness['sample'] -= .05 if index<5 else .40
        elif mode=='copied':
            witness['source'] = 'report'
        elif mode=='gaps':
            witness['sample'] -= .05
            if index%4==2:
                witness['arrival'] += .12
            if index%4==3:
                witness = None
        elif mode!='equal':
            raise ValueError('unknown example')
        index += 1
        yield dict(event,witness=witness)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',choices=['equal','copied','jump','gaps'])
    args = p.parse_args()
    try:
        stream = demo(args.demo) if args.demo else map(json.loads,sys.stdin)
        result = audit(stream)
    except (TypeError,KeyError,ValueError,OverflowError):
        p.error('invalid episode or witness fields, check the documented format and delivery order')
    print(json.dumps(result,allow_nan=False,indent=2))
