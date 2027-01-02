"""Pair the effects of report age under estimated and exact timestamp selection."""
import argparse
from collections import Counter
import csv
from itertools import product
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'
JOINT = ROOT/'projection_true_time_joint.csv'
STATES = ('quiet', 'gained', 'lost', 'persistent')


def require(ok):
    if not ok:
        raise ValueError('inconsistent joint timing counts')


def read(path):
    with path.open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def classify(a, b, c, d):
    """Arguments are estimated and exact at nominal age, then estimated and exact at extra age."""
    return STATES[2*int(a)+int(c)], STATES[2*int(b)+int(d)]


def calculate(archives):
    from .projection_true_time import ARMS, replay
    _, masks, alarms, _ = replay(archives)
    baseline = masks[0, 0]
    same = (masks == baseline).all(axis=(0, 1))
    enough = (baseline[:, None] & [1, 2, 4, 8]).astype(bool).sum(axis=1) >= 2
    paired = same & enough
    quiet = paired & ~alarms[:, 0].any(0)
    rows = []
    for j, (axis, m) in enumerate(ARMS):
        chosen = paired if j == 0 else quiet
        totals = Counter(classify(*pattern) for pattern in alarms[:, j][:, chosen].T)
        for u, v in product(STATES, repeat=2):
            rows.append(dict(axis=axis, shift_m=m, estimated=u, exact=v, windows=totals[u, v]))
    return rows


def margins(row, rule):
    n, before, after, gained, lost = [int(row[rule+'_'+k]) for k in ('n','before','after','gain','loss')]
    require(before-lost == after-gained)
    return [n-before-gained, gained, lost, before-lost]


def check(rows):
    ref = {(x['axis'], int(x['shift_m'])): x for x in read(ROOT/'projection_true_time_age.csv')
           if x['scope'] == 'quiet' or x['axis'] == 'control'}
    require(len(ref) == 5 and len(rows) == 80)
    counts = {(x['axis'], int(x['shift_m']), x['estimated'], x['exact']): int(x['windows']) for x in rows}
    require(set(counts) == {(*k, a, b) for k in ref for a, b in product(STATES, repeat=2)})
    require(min(counts.values()) >= 0)
    for k, row in ref.items():
        require([sum(counts[*k, a, b] for b in STATES) for a in STATES] == margins(row, 'estimated'))
        require([sum(counts[*k, a, b] for a in STATES) for b in STATES] == margins(row, 'exact'))
        if k[0] != 'control':
            require(sum(margins(row, 'estimated')) == counts['control', 0, 'quiet', 'quiet'])
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path, nargs='?', help='optional private v1 archive directory')
    parser.add_argument('--write', type=Path, help='fresh aggregate CSV, requires archives')
    args = parser.parse_args()
    if args.archives is None:
        if args.write:
            parser.error('writing requires archives')
        check(read(JOINT))
        print('Verified 80 cells against the paired age summaries.')
    else:
        rows = calculate(args.archives)
        counts = check(rows)
        if args.write:
            with args.write.open('x', newline='', encoding='utf8') as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        require(check(read(args.write or JOINT)) == counts)
        print('Reconstructed all joint timing outcomes from measured optical anchors.')
