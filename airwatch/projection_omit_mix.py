"""Passage sensitivity of the paired comparison of exposure errors in Section V-I."""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from pathlib import Path

from . import projection_omit_all as joint, projection_omit_nearest as timing
from .projection_pick import ROOT, read
from .projection_omit_windows import require


TABLE = ROOT / 'projection_omit_mix.csv'
ARMS = {'control': 0, 'forward': 1, 'rear': 3}
FIELDS = ('outcome', 'scheduled', 'eligible', 'closer_only', 'farther_only', 'passages')


def reconstruct(root):
    """First freeze both decisions, then rank exposures by their error against the simulated epochs."""
    grouped = defaultdict(Counter)
    for p, (key, e, h, frames, epochs, _) in joint.grouped_windows(root, rear=True):
        counts = grouped[p]
        counts['scheduled'] += 1
        _, rank = timing.classify(key, e, h, frames, epochs)
        if rank not in ('lower', 'upper'):
            continue
        _, base, _, low, _, high = key
        near, far = (low, high) if rank == 'lower' else (high, low)
        for arm, index in ARMS.items():
            if index and not (base[0] == near[0] == far[0] == 'Q'):
                continue
            counts[arm, 'eligible'] += 1
            counts[arm, 'closer_only'] += near[index] == 'W' and far[index] == 'Q'
            counts[arm, 'farther_only'] += near[index] == 'Q' and far[index] == 'W'
    hist = Counter((arm, c['scheduled'], *(c[arm, k] for k in FIELDS[2:5]))
                   for c in grouped.values() for arm in ARMS)
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(hist.items())]


def rates(groups):
    """Three ways to weight a paired contrast. Each input is scheduled, eligible, signed difference."""
    require(groups and all(s >= n > 0 and abs(d) <= n for s, n, d in groups))
    return dict(pooled=Fraction(sum(d for s, n, d in groups), sum(n for s, n, d in groups)),
                equal=sum(Fraction(d, n) for s, n, d in groups)/len(groups),
                schedule_equal=sum(Fraction(d, s) for s, n, d in groups) /
                               sum(Fraction(n, s) for s, n, d in groups),
                coverage=Fraction(sum(n for s, n, d in groups), sum(s for s, n, d in groups)),
                equal_coverage=sum(Fraction(n, s) for s, n, d in groups)/len(groups))


def contrast(groups):
    require(len(groups) >= 2)
    full = rates(groups)
    subsets = [rates(groups[:i]+groups[i+1:]) for i in range(len(groups))]
    result = {k: (v, min(s[k] for s in subsets), max(s[k] for s in subsets)) for k, v in full.items()}
    result['signs'] = tuple(sum((d > 0)-(d < 0) == v for _, _, d in groups) for v in (1, 0, -1))
    return result


def summarize(rows):
    _, parent, _ = timing.summarize(read(timing.TABLE))
    source = timing.ordered(parent['exposure'])
    groups = {arm: [] for arm in ARMS}
    seen = set()
    totals = Counter()
    for r in rows:
        require(set(r) == set(FIELDS))
        arm = r['outcome']
        s, n, a, b, count = values = tuple(int(r[k]) for k in FIELDS[1:])
        key = (arm, *values[:-1])
        require(arm in ARMS and key not in seen and 1 <= count <= 9)
        require(all(str(x) == str(r[k]) for k, x in zip(FIELDS[1:], values, strict=True)))
        require(0 < n <= s <= 15840 and s % 288 == 0 and min(a, b) >= 0 and a+b <= n)
        seen.add(key)
        groups[arm].extend([(s, n, a-b)]*count)
        totals['closer_only_'+arm] += a*count
        totals['farther_only_'+arm] += b*count
    schedules = sorted(s for s, _, _ in groups['control'])
    require(len(schedules) == 9 and sum(schedules) == 15840)
    for arm, group in groups.items():
        require(sorted(s for s, _, _ in group) == schedules)
        require(sum(n for _, n, _ in group) == source['common' if arm == 'control' else 'common_quiet'])
        for k in ('closer_only_', 'farther_only_'):
            require(totals[k+arm] == source[k+arm])
    support = {k: sorted((s, n) for s, n, _ in g) for k, g in groups.items()}
    require(support['forward'] == support['rear'])
    require(all(n <= m for (_, n), (_, m) in zip(support['forward'], support['control'], strict=True)))
    return {k: contrast(v) for k, v in groups.items()}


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
    for arm, result in summarize(read(args.write or TABLE)).items():
        print(arm, 'positive, tied, negative', result['signs'])
        for name, items in result.items():
            if name != 'signs':
                print(name, *[f'{100*float(x):.6f}' for x in items])


if __name__ == '__main__':
    main()
