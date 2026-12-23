"""Small local audit of one 5 Hz visual comparison. Accepts arrival events, not labels."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .receiver import Receiver, POLICY, lines
from .pose_evidence import FIELDS


def indication(event, report):
    gate = report['gate']
    fit = report.get('motion_fit', {})
    revised = fit.get('status') == 'estimated'
    stamp = event['decision_s']
    return dict(session=event['session'], track=report['track'], support=report['support'],
                report_s=report['t'], exposure_s=event['t'], decision_s=stamp,
                split_s=gate.get('split_s'), source=gate['source'],
                estimate=fit['method'] if revised else gate['estimate'],
                right_up_m=fit['right_up_m'] if revised else gate['right_up_m'],
                fit_status=fit.get('status'),
                age_sensitivity=fit.get('age_sensitivity') if revised else None,
                visual_model=report.get('residual', {}).get('visual_model'))


def summarize(events, target, hold_ms=250):
    receiver = Receiver(target, hold_ms / 1000., motion_fit=True, pose=True)
    first = origin = None
    statuses, links, active = Counter(), Counter(), Counter()
    velocity, height = Counter(), Counter()
    angles = {field: 0 for field in FIELDS}
    comparable = conflicts = 0
    for event in receiver.run(events):
        if event['kind'] == 'closed':
            end = event
            break
        if origin is None and event['kind'] == 'exposure':
            origin = event['t']
        for report in event.get('reports', ()):
            links[report['support']] += 1
            gate = report.get('gate')
            statuses[gate['status'] if gate else report['status']] += 1
            if gate and gate['active']:
                active[gate['source']] += 1
                if first is None:
                    first = indication(event, report)
            for field, values in report.get('pose', {}).get('estimates', {}).items():
                angles[field] += int('change' in values)
        for row in event.get('velocity', ()):
            velocity[row['status']] += 1
            if row.get('scale_conflict') is not None:
                comparable += 1
                conflicts += int(row['scale_conflict'])
        height.update(row['status'] for row in event.get('height', ()))
    n = sum(links.values())
    released = dict(receiver.feed.released)
    if n != sum(velocity.values()) or n != sum(height.values()) or n != sum(released.values()):
        raise RuntimeError('incomplete receiver accounting')
    return dict(id=target, hold_ms=hold_ms, method=POLICY, first_exposure_s=origin,
                sessions=end['sessions'], positions=n, pending_target=end['pending_target'],
                pending_events=end['pending'], delivery=end['counts'], target_released=released,
                target_rejected=dict(receiver.rejected), links=dict(links),
                gate_status=dict(statuses), active_packets=dict(active), first=first,
                velocity_status=dict(velocity), comparable_scales=comparable,
                scale_conflicts=conflicts, height_status=dict(height),
                pose_change_windows=angles)


def describe(result):
    r = result
    yield f"{r['id']} | {r['sessions']} camera sessions | {r['positions']} released reports | {r['pending_target']} target packets pending"
    released = r['target_released']
    yield (f"Source  {released.get('available', 0)} valid flags, "
           f"{released.get('no_fix', 0)} no fix, {released.get('conflict', 0)} conflicting")
    counts = ', '.join(f'{v} {k}' for k, v in sorted(r['links'].items()))
    yield 'Links  ' + (counts or 'none available')
    measured = r['gate_status'].get('measured', 0)
    alerts = sum(r['active_packets'].values())
    yield f"Position  {measured} measured, {alerts} active packets"
    first = r['first']
    if first:
        dt = first['decision_s'] - r['first_exposure_s']
        x, y = first['right_up_m']
        yield (f"First {first['source']} at {dt:.2f} s from first exposure, "
               f"{first['support']} link, {first['estimate']} estimate")
        yield f"Report minus camera  {x:+.2f} m right, {y:+.2f} m up in the image plane"
        if first['support'] == 'history_only':
            yield 'Association relies on earlier observations. Identity remains provisional.'
        if first['age_sensitivity']:
            age = first['age_sensitivity']['timing_only']
            a, b = age['age_change_ms']
            low, high = age['magnitude_m']
            yield (f"Timing only  {low:.2f} to {high:.2f} m magnitude for "
                   f"{a:+g} to {b:+g} ms of relative age change")
    else:
        yield 'No released position indication. Agreement remains unproven.'
    if r['comparable_scales']:
        yield (f"Velocity  {r['scale_conflicts']} of {r['comparable_scales']} votes disagree "
               "between range sources")
    else:
        yield "Velocity  no comparable range sources"
    yield f"Height  {r['height_status'].get('estimated', 0)} conditional estimates"
    windows = ', '.join(f'{k} {n}' for k, n in r['pose_change_windows'].items() if n)
    yield 'Body and span change windows  ' + (windows or 'none')
    yield 'This comparison cannot establish depth, true identity or the cause of a difference.'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=Path, help='JSONL arrival events, defaults to stdin')
    parser.add_argument('--id', required=True)
    parser.add_argument('--hold-ms', type=int, default=250)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        result = summarize(lines(source), args.id, args.hold_ms)
    if args.json:
        print(json.dumps(result, allow_nan=False, indent=2))
    else:
        print(*describe(result), sep='\n')
