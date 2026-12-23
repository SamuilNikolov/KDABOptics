"""Six-second elevation estimates with bounded gaps in a 5 Hz target feed."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys

import numpy as np

from .arrival import ArrivalQueue, lines
from .bearing_rate import plane
from .clock_stream import released
from .elevation import at_cap
from .elevation_stream import CAPS, solve

GAPS = (0, 1, 2)
LIMITS = (.26, .46, .66)


class History:
    """A missed report may leave a hole. A failed measurement always resets."""
    def __init__(self, gaps):
        if type(gaps) is not int or gaps not in GAPS:
            raise ValueError('gap budget must be zero, one or two')
        self.gaps = gaps
        self.samples = deque(maxlen=64)
        self.last = -math.inf

    def push(self, t, point, fit, when):
        if not math.isfinite(t) or t <= self.last:
            raise ValueError('expected increasing target timestamps')
        q = self.samples
        self.last = t
        if fit['status'] != 'estimated':
            q.clear()
            return dict(status=fit['status'])
        if (fit['t'] != t or point is None or fit['window_s'] != 2.
                or when is None or not math.isfinite(when)
                or not fit['first_s'] <= t-.8 < t+.8 <= fit['last_s'] <= fit['available_s'] <= when
                or fit['available_s'] < t+1.):
            raise ValueError('mismatched or premature bearing')
        track, first, last = fit['track'], fit['first_s'], fit['last_s']
        eye, ray = np.asarray(fit['eye_enu']), np.asarray(fit['ray_enu'])
        derivative = plane(ray).T @ fit['rate_rad_s']
        if q:
            gap = t-q[-1][0]
            if (gap > LIMITS[self.gaps] or gap < .14 or abs(gap-round(gap*5)/5) > .06
                    or track != q[-1][1] or np.linalg.norm(q[0][2]-eye) > .01
                    or first > q[-1][7]):
                q.clear()
        q.append((t, track, eye, ray, derivative, point-eye, first, last))
        while t-q[0][0] > 6.1000001:
            q.popleft()
        span = t-q[0][0]
        intervals = np.diff([a[0] for a in q])
        slots = int(np.rint(intervals*5).sum())+1
        ready = span >= 5.8999999 and slots == 31 and len(q) >= 25
        return dict(status='ready' if ready else 'warming_up', track=track,
                    samples=len(q), duration_s=span, from_s=q[0][0],
                    first_exposure_s=q[0][6], last_exposure_s=q[-1][7],
                    missing_slots=slots-len(q), max_gap_s=float(intervals.max(initial=0.)))


def stream(events, queue, target, gaps=1):
    window = History(gaps)
    previous = None
    for t, point, fit, when, simulated, epoch in released(events, queue, target, 5):
        if epoch != previous:
            previous = epoch
            window = History(gaps)
        row = dict(window.push(t, point, fit, when), id=target, t=t, decision_s=when,
                   simulated_flush=simulated, epoch=epoch, gap_budget=gaps)
        if row['status'] == 'ready':
            result = solve(window)
            row.update(result, report_sigma_m=3., bound_s=.25,
                       stamps_s=[a[0] for a in window.samples])
            if result['status'] == 'estimated':
                row['conditional'] = [at_cap(result, cap) for cap in CAPS]
        yield row


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events', type=Path)
    p.add_argument('--id', required=True)
    p.add_argument('--hold-ms', type=int, default=250)
    p.add_argument('--gaps', type=int, choices=GAPS, default=1)
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source), queue, args.id, args.gaps):
            print(json.dumps(row, allow_nan=False, separators=(',', ':')), flush=True)
    print(json.dumps(dict(queue.counts), sort_keys=True), file=sys.stderr)
