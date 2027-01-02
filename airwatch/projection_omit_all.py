"""Group all calibration omissions by original window and check by direct pinhole projection."""
import argparse
from collections import Counter
from contextlib import ExitStack, closing
import csv
import json
from math import fsum
from pathlib import Path
import sqlite3
from statistics import median

from .projection_omit import TABLE as ERRORS, histogram
from .projection_omit_windows import (TABLE as PAIRS, FIELDS as PAIR_FIELDS, membership, require,
                                      summarize as check_pairs)
from .projection_pick import ROOT, read, unpack


TABLE = ROOT/'projection_omit_all.csv'
FIELDS = ('pool', 'original', 'lower_support', 'lower', 'upper_support', 'upper', 'windows')
MATCHED = ('identical', 'different_frames')


def expand(key):
    """Three contributors give one unaffected and three unavailable omissions."""
    pool, orig, ls, lo, hs, hi = key
    require(pool in ('three', 'equal', 'split'))
    if pool != 'split':
        state = 'neither' if orig == '---' else 'identical'
        require(ls == hs == state and orig == lo == hi)
        unchanged = ('unchanged', state, orig, orig)
        if pool == 'three':
            return [unchanged] + [('missing', 'neither' if orig == '---' else 'lost', orig, '---')]*3
        return [unchanged]*4
    return [('shorter', ls, orig, lo)]*2 + [('longer', hs, orig, hi)]*2


def reason(key, arm):
    """Partition original events in a fixed order. Quiet controls are required for new warnings."""
    pool, orig, ls, lo, hs, hi = key
    if orig[arm] != 'W' or (arm and orig[0] != 'Q'):
        return 'no_event'
    if pool == 'three':
        return 'missing_age'
    if '---' in (lo, hi):
        return 'unavailable'
    if ls not in MATCHED or hs not in MATCHED:
        return 'changed_reports'
    if arm and 'W' in (lo[0], hi[0]):
        return 'control_warning'
    if 'Q' in (lo[arm], hi[arm]):
        return 'quiet'
    return 'persistent'


def summarize(rows):
    counts, projected = Counter(), Counter()
    seen = set()
    for r in rows:
        require(set(r) == set(FIELDS))
        key = tuple(r[k] for k in FIELDS[:-1])
        n = int(r['windows'])
        require(key not in seen and 0 < n <= 15840 and str(n) == str(r['windows']))
        seen.add(key)
        for k in expand(key):
            projected[k] += n
        pool, orig, ls, lo, hs, hi = key
        counts['windows'] += n
        counts[pool] += n
        if pool != 'three' and ls in MATCHED and hs in MATCHED:
            counts['common'] += n
            if orig[0] == lo[0] == hi[0] == 'Q':
                counts['common_quiet'] += n
                for name, state in [('original', orig), ('lower', lo), ('upper', hi)]:
                    counts[name+'_forward'] += n*int(state[1] == 'W')
                    counts[name+'_right'] += n*int(state[2] == 'W')
        for arm, name in enumerate(('control', 'forward', 'right')):
            status = reason(key, arm)
            if status != 'no_event':
                counts[name] += n
                counts[name+'_'+status] += n
    pairs = read(PAIRS)
    prior = check_pairs(pairs)
    require(projected == Counter({tuple(r[k] for k in PAIR_FIELDS[:-1]): int(r['windows']) for r in pairs}))
    require(4*counts['windows'] == prior['total']['windows'])
    for name in ('control', 'forward', 'right'):
        metric = name if name == 'control' else name+'_gain'
        require(4*counts[name] == prior['total']['base_'+metric])
    require(counts['right_persistent'] == counts['common_quiet'])
    require(counts['three']*3 == prior['missing']['windows'])
    require(counts['split']*2 == prior['longer']['windows'])
    require(counts['equal']*4 + counts['three'] == prior['unchanged']['windows'])
    return counts


def corrections(t, m):
    """Read the frozen joint scores' minimizing grid indices. Exclude both target turns first."""
    grid = json.loads(m.execute("SELECT value FROM meta WHERE key='settings'").fetchone()[0])
    require(grid['methods_blind'] == ['centered', 'velocity', 'joint'] and grid['search'] == list(range(-10, 16)))
    choices = {}
    for i, aircraft in t.execute('SELECT id,aircraft FROM turns ORDER BY id'):
        data, = m.execute("""SELECT choices FROM trials WHERE path='turn' AND offset_ticks=5
            AND shift='control' AND condition='pixel' AND fit='curve4' AND id=?""", (i,)).fetchone()
        options = unpack(data, 288, 'b')[2::3]
        require(all(-1 <= v < 26 for v in options))
        choices.setdefault(aircraft, []).append(options)
    require(len(choices) == 5 and all(len(v) == 2 for v in choices.values()))
    pools = {}
    for target in choices:
        draws = []
        for d in range(96):
            estimates = []
            for other in choices:
                if other == target:
                    continue
                turns = [100*grid['search'][a[d]] for a in choices[other] if a[d] >= 0]
                if turns:
                    estimates.append(sum(turns)//len(turns))
            require(len(estimates) in (3, 4))
            center = int(median(estimates))
            estimates.sort()
            gap = (estimates[2]-estimates[1])//2 if len(estimates) == 4 else 0
            draws.append(((len(estimates), center-500, gap), None))
        pools[target] = draws
    require([{k: str(v) for k, v in r.items()} for r in histogram(pools)] == read(ERRORS))
    return pools


def choose(track, receipt, age_ms):
    """30 Hz and 25 ms share a 120 Hz grid. The tolerance is six ticks."""
    require(age_ms % 25 == 0 and 0 <= age_ms <= 1000)
    request = 120*receipt - 3*(age_ms//25)
    return min((s for s in range(request//4-2, request//4+3)
                if 60 <= s <= 30*receipt and s in track and abs(4*s-request) <= 6),
               key=lambda s: (abs(4*s-request), s), default=-1)


def residual(c, edge, point, pixel):
    delta = [u-v for u, v in zip(point, c['enu'], strict=True)]
    z, x, y = [fsum(a*b for a, b in zip(delta, c[k], strict=True)) for k in ('forward', 'right', 'up')]
    f = c['f_px']
    require(z > 0 and f > 0 and c['projection'] == 1)
    u = c['cx']+f*x/z
    v = c['cy']-(edge-c['height'])/2-f*y/z
    require(-.5 <= u < edge-.5 and -.5 <= v < c['height']-.5)
    return ((u-pixel[0])*1000/f, (v-pixel[1])*1000/f)


def classify(track, cam, kept, xyz, heading, w, correction, *, rear=False):
    slots, pairs = [], []
    for k in range(4*w, 4*w+4):
        slot = choose(track, 3+k%12, correction) if kept[k] else -1
        slots.append(slot)
        if slot < 0:
            continue
        x, y, z = xyz[4*k:4*k+3]
        u, v = heading[2*k:2*k+2]
        arms = ((x, y, z), (x+25*u, y+25*v, z), (x+25*v, y-25*u, z))
        if rear:
            arms += ((x-25*u, y-25*v, z),)
        pairs.append([residual(cam['cameras']['cam0'], cam['edge'], p, track[slot]) for p in arms])
    if len(pairs) < 2:
        return slots, '----' if rear else '---', ()
    flags, means = '', []
    for a in range(len(pairs[0])):
        x, y = [fsum(pair[a][k] for pair in pairs)/len(pairs) for k in (0, 1)]
        means.append((x, y))
        flags += 'W' if x*x+y*y >= 25 else 'Q'
    return slots, flags, tuple(means)


def windows(root, *, rear=False):
    """Replay the original and both omission endpoints, retaining timing for paired audits."""
    for _, row in grouped_windows(root, rear=rear):
        yield row


def grouped_windows(root, *, rear=False):
    """The passage key is used only to accumulate counts inside the private replay."""
    with ExitStack() as stack:
        def db(name):
            path = (root/(name+'-v1.sqlite')).resolve(strict=True)
            return stack.enter_context(closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)))

        pools = corrections(db('turn'), db('lag-motion'))
        clock, source = db('pixel-clock'), db('report-projection')
        for i, p, data, meta in source.execute("""SELECT id,passage,slots,camera FROM views
                JOIN checks USING(id) WHERE profile='guarded' AND clock='shared'"""):
            if any((folder/'STOP').exists() for folder in (root, root.parent, root/'panel536', root/'clock12')):
                raise RuntimeError('stopped')
            expected = unpack(data, 1152, 'h')
            cam = json.loads(meta)
            track = {s: (x, y) for s, x, y in source.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
            target, kept, xyz, heading, jitter = clock.execute("""SELECT aircraft,kept,reported,unit,jitter_s FROM packets
                JOIN passages ON passages.id=passage WHERE passage=? AND scenario='same'""", (p,)).fetchone()
            kept = unpack(kept, 1152, 'B')
            offsets = unpack(jitter, 1152, 'd')
            require(all(-.05 <= t <= .05 for t in offsets))
            xyz, heading = unpack(xyz, 4608, 'd'), unpack(heading, 2304, 'd')
            for w in range(288):
                (k, e, h), _ = pools[target][w//3]
                center = e+500
                args = track, cam, kept, xyz, heading, w
                slots, orig, base = classify(*args, center, rear=rear)
                require(tuple(slots) == expected[4*w:4*w+4])
                pool = 'three' if k == 3 else 'equal' if h == 0 else 'split'
                variants, frames, vectors = [], [slots], [base]
                for correction in (center-h, center+h):
                    alt, flags, means = classify(*args, correction, rear=rear)
                    variants.extend([membership(slots, alt), flags])
                    frames.append(alt)
                    vectors.append(means)
                epoch = [3+j%12-.5+offsets[j] for j in range(4*w, 4*w+4)]
                yield p, ((pool, orig, *variants), e, h, frames, epoch, vectors)


def reconstruct(root):
    counts = Counter(key for key, *_ in windows(root))
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path)
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    require(not args.write or args.archives)
    if args.archives:
        rows = reconstruct(args.archives)
        summarize(rows)
        if args.write:
            with args.write.open('x', encoding='utf-8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=FIELDS, lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
        require([{k: str(v) for k, v in r.items()} for r in rows] == read(args.write or TABLE))
    print(dict(summarize(read(args.write or TABLE))))


if __name__ == '__main__':
    main()
