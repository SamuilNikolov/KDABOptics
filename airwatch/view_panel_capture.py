"""Acquire one fixed, hash-pinned set of offscreen recordings sequentially."""
from dataclasses import asdict
import json
import subprocess
import sys
import time

import numpy as np

from .flight_pilot import record, reserves
from .flight_pilot_check import verify
from .reserve_protocol import digest, write_once
from .view_panel import SKY, VERSION, guard, parser, read_design, scenario, schedule


def folder(root, i, view):
    if (i, view) not in schedule():
        raise ValueError('unknown recording')
    return root/'recordings'/f'{i:02d}_{view}'


def next_attempt(base, retry=False):
    """Reuse a completed take, never repeat a finished capture or overwrite an attempt."""
    entries = list(base.glob('attempt*'))
    if len(entries) > 2 or set(entries) != {base/f'attempt{j+1}' for j in range(len(entries))}:
        raise ValueError('unexpected attempt history')
    done = [p for p in entries if (p/'complete.local.json').is_file()]
    if done:
        if done != [base/f'attempt{len(entries)}']:
            raise ValueError('an earlier complete take exists')
        return done[0], False
    if len(entries) == 2 or (entries and not retry):
        raise ValueError('inspect unfinished capture before a single explicit retry')
    return base/f'attempt{len(entries)+1}', True


def audit(path, i, view, proof, design):
    spec, eyes = scenario(i)
    request = json.loads((path/'request.local.json').read_bytes())
    if (request['eye'] != eyes[view].tolist() or request['sky'] != SKY
            or request['hashes'] != design['parameters']['capture']
            or request['protocol'] != VERSION+'_'+proof or request['spec'] != asdict(spec)):
        raise ValueError('recording does not match design')
    stats = verify(path, spec)
    if (stats['center_min_margin_px'] < 100. or stats['other_origins_inside']
            or stats['circuit_lower_m'] < 100. or not np.isfinite(list(stats.values())).all()
            or (view == 'near' and stats['max_axis_deg'] > 15.)
            or (view == 'oblique' and stats['min_axis_deg'] < 30.)):
        raise ValueError('unexpected realized geometry, retain and inspect before scoring')
    return dict(attempt=path.name, proof=digest(path/'complete.local.json'), checks=stats)


def wait_for_reserves(a):
    end = time.monotonic()+180.
    while True:
        guard(a.root, a.stop_dir, a.until, 15*60)
        try:
            reserves(launch=True)
            return
        except InterruptedError:
            if time.monotonic() >= end:
                raise
            time.sleep(5.)


def acquire(a):
    guard(a.root, a.stop_dir, a.until, 15*60)
    design = read_design(a.root, a.proof)
    ordered = list(schedule())
    if a.one is not None:
        i, view = ordered[a.one]
        take, fresh = next_attempt(folder(a.root, i, view), a.retry == a.one)
        if not fresh:
            raise ValueError('already recorded')
        wait_for_reserves(a)
        spec, eyes = scenario(i)
        record(take, a.until, [a.root, a.root.parent, *a.stop_dir], spec, eyes[view], SKY,
               VERSION+'_'+a.proof)
        return
    results = []
    for n, (i, view) in enumerate(ordered):
        guard(a.root, a.stop_dir, a.until)
        base = folder(a.root, i, view)
        take, fresh = next_attempt(base, a.retry == n)
        if fresh:
            wait_for_reserves(a)
            args = [sys.executable, '-B', '-m', 'airwatch.view_panel_capture', str(a.root),
                    '--proof', a.proof, '--until', a.until.isoformat(), '--one', str(n)]
            for path in a.stop_dir:
                args.extend(['--stop-dir', str(path)])
            if a.retry == n:
                args.extend(['--retry', str(n)])
            print('Scheduled capture', n, 'of', len(ordered), flush=True)
            subprocess.run(args, check=True)
        guard(a.root, a.stop_dir, a.until)
        validated = audit(take, i, view, a.proof, design)
        results.append(dict(flight=i, view=view, **validated))
        print('Checked', len(results), 'of', len(ordered), flush=True)
    guard(a.root, a.stop_dir, a.until)
    read_design(a.root, a.proof)
    marker = a.root/'captures.local.json'
    payload = dict(design=a.proof, records=results)
    if not marker.exists():
        write_once(marker, payload)
    if json.loads(marker.read_bytes()) != payload:
        raise ValueError('completed recording manifest changed')


if __name__ == '__main__':
    p = parser()
    p.description = __doc__
    p.add_argument('--proof', required=True)
    p.add_argument('--one', type=int, choices=range(len(list(schedule()))), help='child process index')
    p.add_argument('--retry', type=int, choices=range(len(list(schedule()))),
                   help='one confirmed incomplete schedule index')
    acquire(p.parse_args())
