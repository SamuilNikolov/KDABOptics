"""Replay a requirement that the selected track appear on the nearest recorded frame."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from math import fsum, hypot, isfinite
from pathlib import Path
import sqlite3

from .projection_pick import ROOT, TABLE as PARENT, nearest, read, unpack, validate


TABLE = ROOT/'projection_recorded.csv'
KEYS = ('original_pairs', 'retained_pairs', 'original', 'retained')
ARMS = (('control', 0), ('along', 25), ('right', 25))


def require(ok):
    if not ok:
        raise ValueError('inconsistent nearest recorded frame comparison')


def decision(vectors):
    """Norm of the mean scaled vector. Preserve unavailable outcomes explicitly."""
    if len(vectors) < 2:
        return '-'
    x, y = zip(*vectors, strict=True)
    require(all(map(isfinite, x+y)))
    return 'W' if hypot(fsum(x), fsum(y)) >= 5*len(vectors) else 'Q'


def indicators(flags):
    if flags == '---':
        return Counter()
    require(len(flags) == 3 and set(flags) <= {'Q', 'W'})
    c, f, r = (x == 'W' for x in flags)
    return Counter(usable=1, control=int(c), quiet=int(not c), forward=int(f), right=int(r),
                   forward_gain=int(f and not c), forward_loss=int(c and not f),
                   right_gain=int(r and not c), right_loss=int(c and not r))


def summarize(rows, original=None):
    """Cross-check the entire baseline before interpreting changes in availability."""
    original = read(PARENT) if original is None else original
    validate(original)
    reference = {r['group']: Counter() for r in original}
    sizes = [Counter() for _ in range(5)]
    seen = set()
    groups = {name: Counter() for name in ('unavailable', 'same', 'dropped', 'rescored')}
    for row in rows:
        require(set(row) == {*KEYS, 'windows'})
        i, j, n = (int(row[k]) for k in ('original_pairs', 'retained_pairs', 'windows'))
        before, after = row['original'], row['retained']
        key = (i, j, before, after)
        require(key not in seen and 0 <= j <= i <= 4 and n > 0)
        seen.add(key)
        require((i < 2) == (before == '---') and (j < 2) == (after == '---'))
        require(i != j or before == after)
        old, new = indicators(before), indicators(after)
        sizes[i]['windows'] += n
        sizes[i].update({k: n*v for k, v in old.items()})
        cohort = 'no_pair' if not i else ('single_' if i == 1 else 'usable_') + ('same' if i == j else 'different')
        ref = reference[cohort]
        ref.update(windows=n, pairs=n*i, different=n*(i-j))
        ref.update({k: n*v for k, v in old.items()})
        group = 'unavailable' if i < 2 else 'same' if i == j else 'dropped' if j < 2 else 'rescored'
        c = groups[group]
        c.update(windows=n, original_pairs=n*i, retained_pairs=n*j)
        for k in old.keys() | new.keys():
            c['original_'+k] += n*old[k]
            c['retained_'+k] += n*new[k]
            if j >= 2:
                c['added_'+k] += n*int(new[k] > old[k])
                c['removed_'+k] += n*int(new[k] < old[k])
        if j >= 2 and before != after:
            c['changed_decisions'] += n
    for row in original:
        ref = reference[row['group']]
        for k in ('windows', 'pairs', 'different', 'control', 'quiet', 'forward_gain', 'forward_loss', 'right_gain'):
            require(ref[k] == int(row[k]))
        require(not ref['right_loss'])
    cells = [r for r in read(ROOT/'projection_epoch_support.csv')
             if r['group'] == 'cell' and r['clock'] == 'shared']
    for i, size in enumerate(sizes):
        for key in ('windows', 'control', 'quiet', 'forward', 'right', 'new_forward', 'new_right'):
            name = key[4:]+'_gain' if key.startswith('new_') else key
            require(size[name] == sum(int(r[key]) for r in cells if int(r['pairs']) == i))
    totals = sum(groups.values(), Counter())
    for k in ('usable', 'control', 'forward', 'right', 'forward_gain', 'forward_loss', 'right_gain', 'right_loss'):
        require(totals['retained_'+k] == totals['original_'+k] - groups['dropped']['original_'+k]
                + totals['added_'+k] - totals['removed_'+k])
    return groups, totals


def compare(projection, clock):
    """Use private archives only on explicit replay. Verify both rules against a scalar sum."""
    import json
    import numpy as np
    from optics import lens_from_record
    from .report_projection import CASES, CUT, evaluate
    from .report_projection_study import packets

    counts = Counter()
    views = list(projection.execute("SELECT id,passage,camera,available FROM views WHERE profile='guarded'"))
    require(len(views) == 55 and len({p for _, p, _, _ in views}) == 9)
    for i, passage, camera, available in views:
        lens = lens_from_record(json.loads(camera), 0, True)
        age, kept, scenarios = packets(clock, passage, 'shared')
        reports = scenarios[[CASES.index(arm) for arm in ARMS]]
        frames = [k for k, present in enumerate(unpack(available, 480, 'B')) if present and k >= 60]
        xy = {k: (x, y) for k, x, y in projection.execute(
            'SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
        track = sorted(xy)
        require(set(track).issubset(frames))
        data, = projection.execute("SELECT slots FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
        selected = unpack(data, 1152, 'h')
        anchors = np.full((96, 12, 2), np.nan)
        use = np.zeros((96, 12), dtype=bool)
        # Decide inclusion before projection. Both policies use one frozen track.
        for k, observed in enumerate(selected):
            draw, slot = divmod(k, 12)
            t = slot+3
            target = t-age[draw, slot]
            chosen = nearest(track, t, target) if kept[draw, slot] else None
            require(observed == (-1 if chosen is None else chosen))
            if chosen is not None:
                anchors[draw, slot] = xy[chosen]
                use[draw, slot] = chosen == nearest(frames, t, target)
        valid = np.isfinite(anchors[..., 0])
        runs = []
        for policy, mask in enumerate((valid, use)):
            delta, masks, uv, inside = evaluate(lens, reports, anchors, ~mask)
            require(np.all(inside[:, mask]) and np.all(masks == masks[0]))
            if policy == 0:
                for a, (axis, m) in enumerate(ARMS):
                    values, bits = projection.execute("""SELECT delta,pairs FROM trials WHERE id=?
                        AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                    np.testing.assert_array_equal(delta[a].ravel(), unpack(values, 576, 'd'))
                    np.testing.assert_array_equal(masks[a].ravel(), unpack(bits, 288, 'B'))
            vectors = ((uv-anchors)*1000/lens.f).reshape(3, 288, 4, 2)
            norm = np.linalg.norm(delta, axis=-1).reshape(3, 288)
            result = []
            for w, bits in enumerate(mask.reshape(288, 4)):
                require(masks[0].ravel()[w] == sum((1 << j) for j in range(4) if bits[j]))
                n = int(bits.sum())
                require(np.all(np.isnan(norm[:, w])) if n < 2 else np.all(np.isfinite(norm[:, w])))
                flags = ''.join(decision(a[w, bits]) for a in vectors)
                for flag, value in zip(flags, norm[:, w], strict=True):
                    require(flag == ('-' if n < 2 else 'W' if value >= CUT else 'Q'))
                result.append((n, flags))
            runs.append(result)
        for (i0, a), (i1, b) in zip(*runs, strict=True):
            counts[i0, i1, a, b] += 1
    return [dict(zip(KEYS, key, strict=True), windows=n) for key, n in sorted(counts.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', nargs=3, type=Path, metavar=('PROJECTION', 'CLOCK', 'NEW_CSV'))
    args = parser.parse_args()
    if args.replay:
        a, b, out = args.replay
        def private(path):
            return closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro', uri=True))
        with private(a) as projection, private(b) as clock:
            rows = compare(projection, clock)
        summarize(rows)
        with out.open('x', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=(*KEYS, 'windows'), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        rows = read(TABLE)
    groups, totals = summarize(rows)
    for key, counts in [*groups.items(), ('total', totals)]:
        print(key, {k: v for k, v in sorted(counts.items()) if v})


if __name__ == '__main__':
    main()
