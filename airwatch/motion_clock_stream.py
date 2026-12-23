"""Replay a fixed-lag timing comparison under four motion hypotheses at nominal 5 Hz."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .clock_motion import compare
from .clock_stream import Window, released


class History(Window):
    """Use the short-window link, exposure and gap rules on longer histories."""
    def __init__(self, duration):
        if not 6. <= duration <= 90.:
            raise ValueError('expected 6 to 90 seconds')
        super().__init__(5, min(15., duration))
        self.duration = duration
        self.samples = deque(maxlen=1024)

    def solve(self, sigma, bound):
        t, _, _, r, v, p, _, _ = zip(*self.samples)
        result = compare(t, r, v, p, sigma=sigma, bound=bound)
        if result['status'] == 'estimated':
            result['sign'] = int(result['low_s'] > 0.) - int(result['high_s'] < 0.)
        return result


def stream(events, queue, target, duration=30., sigma=3., bound=.25):
    if not 0. < sigma < math.inf or not 0. < bound <= 1.:
        raise ValueError('invalid report error or maximum time shift')
    window = History(duration)
    previous = None
    for stamp, point, fit, when, simulated, epoch in released(events, queue, target, 5):
        if epoch != previous:
            window = History(duration)
            previous = epoch
        row = dict(window.push(stamp, point, fit), id=target, t=stamp, decision_s=when,
                   simulated_flush=simulated, epoch=epoch, requested_s=duration,
                   report_sigma_m=sigma, bound_s=bound)
        if row['status'] == 'ready':
            row.update(window.solve(sigma, bound))
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=Path, help='mixed arrival JSONL, otherwise stdin')
    parser.add_argument('--id', required=True)
    parser.add_argument('--hold-ms', type=int, default=250)
    parser.add_argument('--duration', type=float, default=30.)
    parser.add_argument('--sigma', type=float, default=3.)
    parser.add_argument('--bound', type=float, default=.25)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source), queue, args.id, args.duration, args.sigma, args.bound):
            print(json.dumps(row, allow_nan=False, separators=(',', ':')), flush=True)
    print(json.dumps(dict(queue.counts), sort_keys=True), file=sys.stderr)


if __name__ == '__main__':
    main()
