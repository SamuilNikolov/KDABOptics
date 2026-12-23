"""Local stream of discrepancy slopes under three clock assumptions."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .clock_stream import released
from .gap_evidence import Packet
from .transverse_trend import Trend, interval


def stream(events, queue, target, hz=5, duration=8., bound=.25):
    engine = Trend(hz, duration, bound)
    for stamp, point, estimate, when, simulated, epoch in released(events, queue, target, hz):
        row = dict(id=target, t=stamp, decision_s=when, simulated_flush=simulated, epoch=epoch)
        if estimate['status']!='estimated':
            engine = Trend(hz, duration, bound)
            yield dict(row, status=estimate['status'])
            continue
        result = engine.push(Packet(stamp, when, point, observation=estimate, epoch=epoch))
        if result is None:
            yield dict(row, status='warming_up' if engine.q else 'outside_geometry')
            continue
        profiles = {k:interval(result, clock=k) for k in result['timing']}
        yield dict(row, status='estimated', first_s=result['first_s'], samples=result['samples'],
                   duration_s=result['duration_s'], rate_mps=result['rate_mps'],
                   scale_mps=result['scale_mps'], bound_s=bound, intervals=profiles)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events', type=Path, help='otherwise stdin')
    p.add_argument('--id', required=True)
    p.add_argument('--report-hz', type=int, choices=(1,2,5,10), default=5)
    p.add_argument('--hold-ms', type=int, default=250)
    p.add_argument('--duration', type=float, default=8.)
    p.add_argument('--bound', type=float, default=.25)
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source), queue, args.id, args.report_hz, args.duration, args.bound):
            print(json.dumps(row, allow_nan=False, separators=(',', ':')), flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
