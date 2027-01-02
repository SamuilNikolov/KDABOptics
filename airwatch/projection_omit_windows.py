"""Apply each aircraft omission to frozen Guarded reports and track measurements."""
import argparse
from collections import Counter
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3

from .projection_omit import TABLE as ERRORS, check_private, histogram, summarize as calibration
from .projection_pick import ROOT, nearest, read, unpack
from .projection_recorded import ARMS, TABLE as BASE, indicators, summarize as baseline


TABLE = ROOT/'projection_omit_windows.csv'
FIELDS = ('correction', 'support', 'original', 'omitted', 'windows')
CHANGES = ('missing', 'unchanged', 'shorter', 'longer')
SUPPORT = ('neither', 'lost', 'recovered', 'different_reports', 'different_frames', 'identical')
MEASURES = ('usable', 'control', 'quiet', 'forward', 'forward_gain', 'forward_loss', 'right', 'right_gain', 'right_loss')


def require(ok):
    if not ok:
        raise ValueError('inconsistent omission comparison')


def membership(x, y):
    """Compare four ordered recording indices per policy. Negative denotes a missing pair."""
    require(len(x) == len(y) == 4)
    a, b = [tuple(i for i, t in enumerate(v) if t >= 0) for v in (x, y)]
    if len(a) < 2:
        return 'neither' if len(b) < 2 else 'recovered'
    if len(b) < 2:
        return 'lost'
    if a != b:
        return 'different_reports'
    return 'identical' if all(x[j] == y[j] for j in a) else 'different_frames'


def summarize(rows):
    change, support = {k: Counter() for k in CHANGES}, {k: Counter() for k in SUPPORT}
    seen = set()
    for r in rows:
        require(set(r) == set(FIELDS))
        kind, state, before, after = key = tuple(r[k] for k in FIELDS[:-1])
        n = int(r['windows'])
        require(key not in seen and 0 < n <= 63360 and str(n) == str(r['windows']))
        seen.add(key)
        require(kind in CHANGES and state in SUPPORT)
        a, b = indicators(before), indicators(after)
        require(bool(a) == (state not in ('neither', 'recovered')))
        require(bool(b) == (state not in ('neither', 'lost')))
        if kind == 'missing':
            require(not b)
        if kind == 'unchanged':
            require(state in ('neither', 'identical'))
        if kind in ('shorter', 'longer'):
            require(n % 2 == 0)
        if kind == 'missing':
            require(n % 3 == 0)
        if state == 'identical':
            require(before == after)
        cell = Counter(windows=n)
        for k in MEASURES:
            cell['base_'+k] = n*a[k]
            cell['new_'+k] = n*b[k]
            if a and b:
                cell['added_'+k] = n*int(b[k] > a[k])
                cell['removed_'+k] = n*int(a[k] > b[k])
        if a['quiet'] and b['quiet']:
            cell['both_quiet'] = n
            for k in ('forward', 'right'):
                cell['paired_'+k] = n*a[k]
                cell['revised_'+k] = n*b[k]
                cell['appeared_'+k] = n*int(b[k] > a[k])
                cell['cleared_'+k] = n*int(a[k] > b[k])
        change[kind].update(cell)
        support[state].update(cell)
    total = sum(support.values(), Counter())
    require(total == sum(change.values(), Counter()))
    _, parent = baseline(read(BASE))
    require(total['windows'] == 4*parent['windows'])
    for k in MEASURES:
        require(total['base_'+k] == 4*parent['original_'+k])
        require(total['new_'+k] == total['base_'+k] - support['lost']['base_'+k]
                + support['recovered']['new_'+k] + total['added_'+k] - total['removed_'+k])
        # Every nonzero gap produces two identical omissions on each side.
        for group in ('shorter', 'longer'):
            require(change[group]['base_'+k] % 2 == change[group]['new_'+k] % 2 == 0)
        require(change['shorter']['base_'+k] == change['longer']['base_'+k])
    require(change['shorter']['windows'] == change['longer']['windows'])
    require(all(g['windows'] % 3 == 0 for g in change.values()))
    require(change['missing']['windows'] % 9 == 0 and change['missing']['windows'] > 0)
    matched = support['identical'] + support['different_frames']
    for k in ('forward', 'right'):
        require(matched['paired_'+k] + matched['appeared_'+k] - matched['cleared_'+k]
                == matched['revised_'+k])
    return dict(total=total, matched=matched, **change, **support)


def reconstruct(root):
    import numpy as np
    from optics import lens_from_record
    from .report_projection import CASES, CUT, evaluate
    from .report_projection_study import packets

    def stop():
        if any((folder/'STOP').exists() for folder in (root, root.parent, root/'panel536', root/'clock12')):
            raise RuntimeError('stopped')

    def db(name):
        path = (root/(name+'-v1.sqlite')).resolve(strict=True)
        return closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True))

    stop()
    pools = check_private(root)
    calibration(histogram(pools))
    require([{k: str(v) for k, v in r.items()} for r in histogram(pools)] == read(ERRORS))
    counts = Counter()
    with db('report-projection') as projection, db('pixel-clock') as clock:
        targets = dict(clock.execute('SELECT id,aircraft FROM passages'))
        views = list(projection.execute("SELECT id,passage,camera FROM views WHERE profile='guarded'"))
        require(len(views) == 55 and len(targets) == 9 and set(targets.values()) == set(pools))
        for i, passage, camera in views:
            stop()
            lens = lens_from_record(json.loads(camera), 0, True)
            age, kept, scenarios = packets(clock, passage, 'shared')
            reports = scenarios[[CASES.index(arm) for arm in ARMS]]
            xy = {k: (x, y) for k, x, y in projection.execute(
                'SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
            track = sorted(xy)
            source = pools[targets[passage]]
            base = [500+key[1] for key, _ in source]
            np.testing.assert_allclose(age*1000, np.broadcast_to(np.array(base)[:, None], age.shape),
                                       rtol=0., atol=1e-8)
            epochs = [base, *zip(*(alternatives for _, alternatives in source), strict=True)]
            require(len(epochs) == 5)
            for run, corrections in enumerate(epochs):
                anchors = np.full((96, 12, 2), np.nan)
                selected = np.full((96, 12), -1, int)
                for d, correction in enumerate(corrections):
                    if correction is None:
                        continue
                    require(0 <= correction <= 1000)
                    for j in range(12):
                        if kept[d, j]:
                            s = nearest(track, j+3, j+3-correction/1000)
                            if s is not None:
                                selected[d, j] = s
                                anchors[d, j] = xy[s]
                delta, masks, _, inside = evaluate(lens, reports, anchors, selected < 0)
                require(np.all(inside[:, selected >= 0]) and np.all(masks == masks[0]))
                if not run:
                    data, = projection.execute("SELECT slots FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
                    np.testing.assert_array_equal(selected.ravel(), unpack(data, 1152, 'h'))
                    for a, (axis, m) in enumerate(ARMS):
                        values, bits = projection.execute("""SELECT delta,pairs FROM trials WHERE id=?
                            AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                        np.testing.assert_array_equal(delta[a].ravel(), unpack(values, 576, 'd'))
                        np.testing.assert_array_equal(masks[a].ravel(), unpack(bits, 288, 'B'))
                scores = np.linalg.norm(delta, axis=-1).reshape(3, 288)
                indices = selected.reshape(288, 4)
                good = (indices >= 0).sum(axis=1) >= 2
                require(np.all(np.isfinite(scores) == good))
                states = [''.join('W' if x >= CUT else 'Q' for x in col) if ok else '---'
                          for col, ok in zip(scores.T, good, strict=True)]
                if not run:
                    original, initial = indices, states
                    continue
                for w, (a, b) in enumerate(zip(initial, states, strict=True)):
                    t, u = base[w//3], corrections[w//3]
                    change = 'missing' if u is None else 'unchanged' if u == t else 'shorter' if u < t else 'longer'
                    counts[change, membership(original[w], indices[w]), a, b] += 1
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
    metrics = ('windows', 'base_usable', 'new_usable', 'base_control', 'new_control', 'base_forward_gain',
               'new_forward_gain', 'base_right_gain', 'new_right_gain', 'both_quiet', 'paired_forward',
               'revised_forward', 'appeared_forward', 'cleared_forward')
    print('group', *metrics)
    for k, c in summarize(read(args.write or TABLE)).items():
        print(k, *(c[name] for name in metrics))


if __name__ == '__main__':
    main()
