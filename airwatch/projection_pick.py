"""Reconcile recorded and tracked frames on the frozen simulated Guarded comparisons."""
import argparse
from bisect import bisect_left
from collections import Counter
from contextlib import closing
import csv
from math import hypot, isfinite, isnan
from pathlib import Path
import sqlite3
import struct
import zlib


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'
TABLE = ROOT/'projection_pick.csv'
FIELDS = ('windows', 'pairs', 'different', 'equal_distance', 'earlier', 'later', 'within_25ms',
          'control', 'quiet', 'forward_gain', 'forward_loss', 'right_gain')
GROUPS = ('no_pair', 'single_same', 'single_different', 'usable_same', 'usable_different')


def check(ok):
    if not ok:
        raise ValueError('inconsistent exposure comparison')


def nearest(slots, receipt, target):
    """Integer frame slots at 30 Hz. Match the original 1e-10 second tie allowance."""
    j = bisect_left(slots, 30*target)
    left = slots[j-1] if j else None
    right = slots[j] if j < len(slots) and slots[j] <= 30*receipt else None
    if left is None or (right is not None and abs(right/30-target) < abs(left/30-target)-1e-10):
        left = right
    return left if left is not None and abs(left/30-target) <= .05+1e-10 else None


def unpack(data, n, kind):
    return struct.unpack('<'+str(n)+kind, zlib.decompress(data))


def count(groups, pairs, warnings):
    c = Counter(windows=1, pairs=len(pairs))
    for raw, chosen, target in pairs:
        err = abs(chosen/30-target)
        gap = err-abs(raw/30-target)
        check(gap >= -1e-10)
        c['within_25ms'] += err <= .025+1e-10
        if raw != chosen:
            c['different'] += 1
            c['equal_distance'] += abs(gap) <= 1e-10
            c['earlier'] += chosen < raw
            c['later'] += chosen > raw
    name = 'no_pair'
    if pairs:
        name = ('single_' if len(pairs) == 1 else 'usable_') + ('different' if c['different'] else 'same')
    if len(pairs) >= 2:
        original, forward, right = warnings
        check(right)
        c.update(control=int(original), quiet=int(not original), forward_gain=int(forward and not original),
                 forward_loss=int(original and not forward), right_gain=int(right and not original))
    groups[name].update(c)


def reconstruct(projection, clock):
    groups = {k: Counter() for k in GROUPS}
    views = list(projection.execute("SELECT id,passage,status,available FROM views WHERE profile='guarded'"))
    check(len(views) == 55 and len({v[1] for v in views}) == 9)
    check(Counter(v[2] for v in views) == dict(used=40, ambiguous=15))
    missing = Counter()
    for i, passage, status, data in views:
        recorded = [j for j, v in enumerate(unpack(data, 480, 'B')) if j >= 60 and v]
        track = [s for s, in projection.execute('SELECT slot FROM observations WHERE id=? ORDER BY slot', (i,))]
        check(set(track).issubset(recorded) and (status == 'used' or not track))
        (times, retained), = clock.execute("""SELECT age_s,kept FROM packets JOIN clocks USING(passage,scenario)
            JOIN passages ON passages.id=passage
            WHERE passage=? AND scenario='same' AND arm='shared'""", (passage,)).fetchall()
        ages, kept = unpack(times, 1152, 'd'), unpack(retained, 1152, 'B')
        data, = projection.execute("SELECT slots FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
        expected = unpack(data, 1152, 'h')
        trials = []
        for axis, shift in (('control', 0), ('along', 25), ('right', 25)):
            mask, delta = projection.execute("""SELECT pairs,delta FROM trials WHERE id=? AND clock='shared'
                                              AND axis=? AND shift=?""", (i, axis, shift)).fetchone()
            trials.append((unpack(mask, 288, 'B'), unpack(delta, 576, 'd')))
        for w in range(288):
            pairs, mask = [], 0
            for b in range(4):
                k = 4*w+b
                receipt = k % 12 + 3
                target = receipt-ages[k]
                check(2 <= target <= receipt and kept[k] in (0, 1))
                raw = chosen = None
                if status == 'used' and kept[k]:
                    raw = nearest(recorded, receipt, target)
                    chosen = nearest(track, receipt, target)
                    if raw is None:
                        missing['no_exposure'] += 1
                    elif chosen is None:
                        missing['no_track'] += 1
                check(expected[k] == (-1 if chosen is None else chosen))
                if chosen is not None:
                    check(raw is not None and (raw == chosen or raw not in track))
                    pairs.append((raw, chosen, target))
                    mask |= 1 << b
            warnings = []
            for masks, delta in trials:
                score = hypot(*delta[2*w:2*w+2])
                check(masks[w] == mask and (isfinite(score) if len(pairs) >= 2 else isnan(score)))
                warnings.append(score >= 5)
            count(groups, pairs, warnings)
    check(missing == {'no_exposure': 130, 'no_track': 739})
    return [dict(group=k, **{f: c[f] for f in FIELDS}) for k, c in groups.items()]


def read(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def validate(rows):
    check(tuple(r['group'] for r in rows) == GROUPS)
    totals = Counter()
    for row in rows:
        check(set(row) == {'group', *FIELDS})
        c = {k: int(row[k]) for k in FIELDS}
        check(all(str(c[k]) == str(row[k]) and c[k] >= 0 for k in FIELDS))
        name, n, pairs = row['group'], c['windows'], c['pairs']
        usable = name.startswith('usable')
        check(2*n <= pairs <= 4*n if usable else pairs == (0 if name == 'no_pair' else n))
        check(n <= c['different'] <= pairs if name.endswith('_different') else c['different'] == 0)
        check(c['different'] == c['earlier']+c['later'] and c['equal_distance'] <= c['later'])
        check(c['within_25ms'] <= pairs and c['control']+c['quiet'] == (n if usable else 0))
        check(c['forward_gain'] <= c['quiet'] == c['right_gain'] and c['forward_loss'] <= c['control'])
        totals.update(c)
    def primary(axis, m):
        row, = [r for r in read(ROOT/'projection_support.csv') if r['profile'] == 'guarded'
                and r['clock'] == 'shared' and r['axis'] == axis and int(r['shift_m']) == m]
        return row
    base, forward, right = primary('control', 0), primary('along', 25), primary('right', 25)
    audit, = [r for r in read(ROOT/'projection_clock_audit.csv') if r['scope'] == 'exposure_minus_requested']
    check(totals['windows'] == int(base['scheduled']))
    check(totals['pairs'] == int(base['report_usable']) == int(audit['measured']))
    check(totals['within_25ms'] == int(audit['within_25ms']))
    check(totals['quiet']+totals['control'] == int(base['window_usable']))
    check(totals['control'] == int(base['warnings']) and totals['right_gain'] == int(right['new_warnings']))
    check(all(int(row['same_mask']) == int(base['window_usable']) for row in (forward, right)))
    check(totals['forward_gain'] == int(forward['new_warnings']))
    check(totals['control'] + totals['forward_gain'] - totals['forward_loss'] == int(forward['warnings']))
    cells = [r for r in read(ROOT/'projection_epoch_support.csv') if r['group'] == 'cell' and r['clock'] == 'shared']
    for k in (0, 1):
        check(sum(int(r['windows']) for r in cells if int(r['pairs']) == k) ==
              sum(int(r['windows']) for r in rows if r['group'].startswith(('no_', 'single_')[k])))
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', nargs=3, type=Path, metavar=('PROJECTION', 'CLOCK', 'NEW_CSV'))
    args = parser.parse_args()
    if args.replay:
        a, b, out = args.replay
        def private(path):
            return closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro', uri=True))
        with private(a) as projection, private(b) as clock:
            rows = reconstruct(projection, clock)
        validate(rows)
        with out.open('x', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=('group', *FIELDS), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        rows = read(TABLE)
    print(dict(validate(rows)))


if __name__ == '__main__':
    main()
