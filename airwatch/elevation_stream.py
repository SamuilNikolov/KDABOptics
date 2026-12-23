"""Replay local camera and report arrivals with conditional elevation diagnostics."""
import argparse
import json
import math
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .clock_stream import Window, released
from .elevation import estimate, at_cap

CAPS = (0., 25., 50., 100., 200., 500.)


def solve(window, sigma=3., bound=.25):
    t, _, _, r, v, p, _, _ = zip(*window.samples)
    return estimate(t, r, v, p, sigma=sigma, bound=bound)


def stream(events, queue, target, hz=5, duration=6., sigma=3., bound=.25, caps=CAPS):
    if (not 0 < sigma < math.inf or not 0 <= bound <= 1 or not caps
            or list(caps) != sorted(set(caps)) or not all(0 <= x < math.inf for x in caps)):
        raise ValueError('invalid uncertainty or unordered horizontal allowances')
    window = Window(hz, duration)
    previous = None
    for t, point, fit, when, simulated, epoch in released(events, queue, target, hz):
        if previous != epoch:
            previous = epoch
            window = Window(hz, duration)
        row = dict(window.push(t, point, fit), id=target, t=t, decision_s=when,
                   simulated_flush=simulated, epoch=epoch)
        if row['status'] == 'ready':
            result = solve(window, sigma, bound)
            row.update(result, report_sigma_m=sigma, bound_s=bound)
            if result['status'] == 'estimated':
                row['conditional'] = [at_cap(result, cap) for cap in caps]
        yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events', type=Path, help='otherwise stdin')
    p.add_argument('--id', required=True)
    p.add_argument('--report-hz', type=int, choices=(1, 2, 5, 10), default=5)
    p.add_argument('--hold-ms', type=int, default=250)
    p.add_argument('--duration', type=float, default=6.)
    p.add_argument('--sigma', type=float, default=3.)
    p.add_argument('--bound', type=float, default=.25)
    p.add_argument('--caps', type=float, nargs='+', default=CAPS)
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source), queue, args.id, args.report_hz, args.duration,
                          args.sigma, args.bound, args.caps):
            print(json.dumps(row, allow_nan=False, separators=(',', ':')), flush=True)
    print(json.dumps(dict(queue.counts), sort_keys=True), file=sys.stderr)


if __name__ == '__main__':
    main()
