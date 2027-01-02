"""Compare warning changes with two retrospective definitions of better alignment."""
import argparse
from collections import Counter
import csv
from math import fsum
from pathlib import Path

from . import projection_omit_all as joint
from .projection_pick import ROOT, read
from .projection_omit_windows import require


TABLE = ROOT / 'projection_omit_nearest.csv'
KEY = joint.FIELDS[:-1]
FIELDS = (*KEY, 'nominal', 'exposure', 'windows')
ORDER = ('lower', 'tie', 'upper')
RULES = ('nominal', 'exposure')


def common(key):
    pool, _, ls, _, hs, _ = key
    return pool != 'three' and ls in joint.MATCHED and hs in joint.MATCHED


def closer(a, b):
    """Distances in seconds. Float roundoff within 0.1 ns is a tie."""
    if abs(a - b) <= 1e-10:
        return 'tie'
    return 'lower' if a < b else 'upper'


def distance(frames, epochs):
    mask = tuple(i for i, f in enumerate(frames) if f >= 0)
    require(len(frames) == len(epochs) == 4 and len(mask) >= 2)
    return mask, fsum(abs(frames[i]/30 - epochs[i]) for i in mask) / len(mask)


def classify(key, e, h, frames, epochs):
    """Score only after optical selection and the three decisions have been fixed."""
    require(h >= 0 and ((key[0] == 'split') == (h > 0)))
    if not common(key):
        return 'excluded', 'excluded'
    (a, _), (b, low), (c, high) = [distance(f, epochs) for f in frames]
    require(a == b == c)
    if h == 0:
        require(frames[0] == frames[1] == frames[2])
        return 'same', 'same'
    return closer(abs(e-h)/1000, abs(e+h)/1000), closer(low, high)


def reconstruct(root):
    counts = Counter()
    errors = []
    for key, e, h, frames, epochs in joint.windows(root):
        for f, t in zip(frames[0], epochs, strict=True):
            if f >= 0:
                errors.append(1000*(f/30 - t))
        counts[(*key, *classify(key, e, h, frames, epochs))] += 1
    reference, = (r for r in read(ROOT / 'projection_clock_audit.csv')
                  if r['scope'] == 'exposure_minus_epoch')
    require(len(errors) == int(reference['measured']))
    require(round(fsum(errors)/len(errors), 6) == float(reference['mean_ms']))
    require(round(fsum(map(abs, errors))/len(errors), 6) == float(reference['mae_ms']))
    for bound in (25, 100):
        require(sum(abs(x) <= bound + 1e-8 for x in errors) == int(reference[f'within_{bound}ms']))
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]


def summarize(rows):
    """Preserve all original windows and compare only common membership and quiet controls."""
    ref = read(joint.TABLE)
    parent = joint.summarize(ref)
    totals, overlap, collapsed = Counter(), Counter(), Counter()
    groups = {rule: {label: Counter() for label in (*ORDER, 'same')} for rule in RULES}
    seen = set()
    for r in rows:
        require(set(r) == set(FIELDS))
        key = tuple(r[k] for k in KEY)
        labels = (r['nominal'], r['exposure'])
        n = int(r['windows'])
        require((key, labels) not in seen and 0 < n <= parent['windows'] and str(n) == str(r['windows']))
        seen.add((key, labels))
        collapsed[key] += n
        if not common(key):
            require(labels == ('excluded', 'excluded'))
            totals['excluded'] += n
            continue
        if key[0] == 'equal':
            require(labels == ('same', 'same'))
        else:
            require(key[0] == 'split' and all(v in ORDER for v in labels))
            overlap[labels] += n
        _, orig, _, low, _, high = key
        cell = Counter(common=n)
        for name, state in [('lower', low), ('original', orig), ('upper', high)]:
            cell[name+'_control'] += n*(state[0] == 'W')
        if low[0] != high[0]:
            cell['lower_only_control' if low[0] == 'W' else 'upper_only_control'] += n
        if low[0] == orig[0] == high[0] == 'Q':
            cell['common_quiet'] += n
            for name, state in [('lower', low), ('original', orig), ('upper', high)]:
                cell[name+'_forward'] += n*(state[1] == 'W')
            if low[1] != high[1]:
                cell['lower_only_forward' if low[1] == 'W' else 'upper_only_forward'] += n
        totals.update(cell)
        for rule, label in zip(RULES, labels, strict=True):
            groups[rule][label].update(cell)
    require(collapsed == Counter({tuple(r[k] for k in KEY): int(r['windows']) for r in ref}))
    require(totals['common'] + totals['excluded'] == parent['windows'])
    for name in ('common', 'common_quiet', 'lower_forward', 'original_forward', 'upper_forward'):
        require(totals[name] == parent[name])
    for group in groups.values():
        require(sum(group.values(), Counter()) == totals - Counter(excluded=totals['excluded']))
        for cell in group.values():
            for outcome in ('control', 'forward'):
                require(cell['upper_'+outcome] - cell['lower_'+outcome] ==
                        cell['upper_only_'+outcome] - cell['lower_only_'+outcome])
    return totals, groups, overlap


def ordered(group):
    """Compare strictly closer to farther. Keep discordant counts even when the net is small."""
    a, b = group['lower'], group['upper']
    counts = Counter(common=a['common']+b['common'], common_quiet=a['common_quiet']+b['common_quiet'])
    for name in ('control', 'forward'):
        for prefix in ('', 'only_'):
            k = prefix+name
            counts['closer_'+k] = a['lower_'+k]+b['upper_'+k]
            counts['farther_'+k] = a['upper_'+k]+b['lower_'+k]
    return counts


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
    totals, groups, overlap = summarize(read(args.write or TABLE))
    print('All', dict(totals))
    print('Nominal vs exposure', dict(overlap))
    for rule in RULES:
        for label, cell in groups[rule].items():
            print(rule, label, dict(cell))
        print(rule, 'strict', dict(ordered(groups[rule])))


if __name__ == '__main__':
    main()
