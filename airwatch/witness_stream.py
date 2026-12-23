"""Apply an already matched receiver timestamp to a JSONL replay, then check the camera."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_bias import reader
from .epoch_demo import load,events
from .epoch_shift import normalize_report
from .latency_witness import METHODS,PositionClock


def retime(source,target,method,counts):
    clock = PositionClock(method)
    recent = {}
    last = float('-inf')
    for e in source:
        now = seconds(e['arrival_s'])
        if now<last:
            raise ValueError('events must follow arrival order')
        last = now
        if e['kind']!='report' or e['data']['id']!=target:
            yield e
            continue
        row = normalize_report(e['data'])
        stamp = seconds(row['t'])
        if stamp>now:
            raise ValueError('future snapshot')
        if not row.get('position_valid',True) or now-stamp>3.:
            counts['invalid_or_old'] += 1
            continue
        recent = {k:v for k,v in recent.items() if now-k<=3.}
        if stamp in recent:
            if recent[stamp]!=row:
                raise ValueError('conflicting contents for same target and snapshot')
            counts['duplicate'] += 1
            continue
        recent[stamp] = row
        declared = seconds(row['position_t'])
        if not 0<=stamp-declared<=.95:
            counts['age_out_of_scope'] += 1
            continue
        tag = row.get('matched_position_t')
        if tag is not None and not 0<=stamp-seconds(tag)<=.95:
            counts['invalid_match'] += 1
            tag = None
        t = clock.update(now,stamp,declared,tag)
        if t is None:
            counts['no_time'] += 1
            continue
        counts['declared' if method=='original' else 'history' if tag is None else 'matched'] += 1
        clean = {k:v for k,v in row.items() if k not in ('seen_pos','matched_position_t')}
        yield dict(e,data=dict(clean,position_t=t))


def demo_tape(item,case):
    # These synthetic tapes share packet identities. Supply only the position
    # update timestamp from the paired metadata-preserving tape.
    tags = {e['data']['t']:normalize_report(e['data'])['position_t']
            for e in item['streams']['clean'] if e['kind']=='report'}
    for e in events(item,case):
        if e['kind']=='report':
            yield dict(e,data=dict(e['data'],matched_position_t=tags[e['data']['t']]))
        else:
            yield e


def demo():
    for label in ('airbus','diamond'):
        item = load(label)
        for case in ('hidden','cancellation','combined'):
            for method in ('original','matched'):
                counts = Counter()
                records = list(reader('DEMO').run(retime(demo_tape(item,case),'DEMO',method,counts)))
                hit = next((r for r in records if r['image_checked']),None)
                yield dict(clip=label,case=case,method=method,
                           image_backed_m=round(hit['change']['estimate_m'],2) if hit else None,
                           released=len(records),timing=dict(counts))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--id')
    parser.add_argument('--clock',choices=METHODS,default='matched')
    parser.add_argument('--demo',action='store_true')
    args = parser.parse_args()
    if args.demo:
        for row in demo():
            print(json.dumps(row,allow_nan=False))
    else:
        if not args.id:
            parser.error('give a target --id or use --demo')
        counts = Counter()
        checker = reader(args.id)
        with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
            for r in checker.run(retime(lines(src),args.id,args.clock,counts)):
                print(json.dumps(r,allow_nan=False),flush=True)
        print(json.dumps(dict(timing=counts,receiver=checker.counts,
                              pending=len(checker.pending),health=checker.health())),file=sys.stderr)
