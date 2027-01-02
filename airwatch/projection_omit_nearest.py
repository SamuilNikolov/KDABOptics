"""Compare warning changes with two retrospective definitions of better alignment."""
import argparse
from collections import Counter
import csv
from math import fsum
from pathlib import Path

from . import projection_balance, projection_omit_all as joint
from .projection_pick import ROOT, read
from .projection_omit_windows import require


TABLE = ROOT / 'projection_omit_nearest.csv'
KEY = joint.FIELDS[:-1]
FIELDS = (*KEY, 'nominal', 'exposure', 'rear', 'windows')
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
    for full, e, h, frames, epochs, _ in joint.windows(root, rear=True):
        pool, orig, ls, low, hs, high = full
        key = pool, orig[:3], ls, low[:3], hs, high[:3]
        rear = orig[3]+low[3]+high[3]
        for f, t in zip(frames[0], epochs, strict=True):
            if f >= 0:
                errors.append(1000*(f/30 - t))
        counts[(*key, *classify(key, e, h, frames, epochs), rear)] += 1
    reference, = (r for r in read(ROOT / 'projection_clock_audit.csv')
                  if r['scope'] == 'exposure_minus_epoch')
    require(len(errors) == int(reference['measured']))
    require(round(fsum(errors)/len(errors), 6) == float(reference['mean_ms']))
    require(round(fsum(map(abs, errors))/len(errors), 6) == float(reference['mae_ms']))
    for bound in (25, 100):
        require(sum(abs(x) <= bound + 1e-8 for x in errors) == int(reference[f'within_{bound}ms']))
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]


def rear_counts(rows):
    """Validate all rearward comparisons, including windows outside the common quiet subset."""
    counts = Counter()
    for r in rows:
        require(len(r['rear']) == 3)
        orig, lo, hi = r['rear']
        for label, decision in zip(('original', 'lower', 'upper'), r['rear'], strict=True):
            require(decision in ('Q', 'W') if r[label] != '---' else decision == '-')
        if r['lower_support'] == 'identical':
            require(orig == lo)
        if r['upper_support'] == 'identical':
            require(orig == hi)
        control = r['original'][0]
        n = int(r['windows'])
        counts['matched'] += n*(orig != '-')
        counts['original'] += n*(control == 'W')
        counts['displaced'] += n*(orig == 'W')
        counts['gain'] += n*(control == 'Q' and orig == 'W')
        counts['loss'] += n*(control == 'W' and orig == 'Q')
        counts['both'] += n*(control == orig == 'W')
    expected = projection_balance.published()['guarded', 'shared', 'along', -25]
    require(counts and all(v == expected[k] for k, v in counts.items()))
    return counts


def summarize(rows):
    """Preserve all original windows and compare only common membership and quiet controls."""
    ref = read(joint.TABLE)
    parent = joint.summarize(ref)
    totals, overlap, collapsed = Counter(), Counter(), Counter()
    groups = {rule: {label: Counter() for label in (*ORDER, 'same')} for rule in RULES}
    seen = set()
    rows = list(rows)
    require(all(set(r) == set(FIELDS) for r in rows))
    rear_counts(rows)
    for r in rows:
        key = tuple(r[k] for k in KEY)
        labels = (r['nominal'], r['exposure'])
        n = int(r['windows'])
        unique = key, labels, r['rear']
        require(unique not in seen and 0 < n <= parent['windows'] and str(n) == str(r['windows']))
        seen.add(unique)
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
            for name, state in [('forward', orig[1]+low[1]+high[1]), ('rear', r['rear'])]:
                base, left, right = state
                cell['original_'+name] += n*(base == 'W')
                cell['lower_'+name] += n*(left == 'W')
                cell['upper_'+name] += n*(right == 'W')
                if left != right:
                    cell[('lower_only_' if left == 'W' else 'upper_only_')+name] += n
                cell['pattern_'+name+'_'+left+base+right] += n
            if low[1] != high[1] and r['rear'][1] != r['rear'][2]:
                cell['both_change'] += n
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
            for outcome in ('control', 'forward', 'rear'):
                require(cell['upper_'+outcome] - cell['lower_'+outcome] ==
                        cell['upper_only_'+outcome] - cell['lower_only_'+outcome])
    return totals, groups, overlap


def ordered(group):
    """Compare strictly closer to farther. Keep discordant counts even when the net is small."""
    a, b = group['lower'], group['upper']
    counts = Counter(common=a['common']+b['common'], common_quiet=a['common_quiet']+b['common_quiet'])
    for name in ('control', 'forward', 'rear'):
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
