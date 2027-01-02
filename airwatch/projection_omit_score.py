"""Split the change in squared score into the control change and displacement interaction."""
import argparse
from collections import Counter
import csv
from math import fsum, isclose
from pathlib import Path

from . import projection_omit_all as joint, projection_omit_nearest as timing
from .projection_pick import ROOT, read
from .projection_omit_windows import require


TABLE = ROOT / 'projection_omit_score.csv'
FIELDS = ('shift', 'decisions', 'control', 'interaction', 'larger', 'change', 'windows')
ARMS = {'forward': 1, 'rear': 3}
SIGNS = ('negative', 'zero', 'positive')


def dot(x, y):
    return fsum(a*b for a, b in zip(x, y, strict=True))


def subtract(x, y):
    return tuple(a-b for a, b in zip(x, y, strict=True))


def sign(x):
    if abs(x) <= 1e-9:
        return 'zero'
    return 'positive' if x > 0 else 'negative'


def components(a, b, x, y):
    """Control vectors a,b and shifted vectors x,y in lower, upper correction order."""
    move = subtract(x, a)
    require(len(move) == 2 and all(abs(v) < 1e-10 for v in subtract(move, subtract(y, b))))
    control = dot(b, b) - dot(a, a)
    interaction = 2*dot(subtract(b, a), move)
    observed = dot(y, y) - dot(x, x)
    require(isclose(control+interaction, observed, abs_tol=1e-9, rel_tol=1e-12))
    return control, interaction, observed


def pattern(a, b, x, y):
    c, i, d = components(a, b, x, y)
    flags = ''.join('W' if dot(v, v) >= 25 else 'Q' for v in (x, y))
    larger = {'positive': 'interaction', 'negative': 'control', 'zero': 'tie'}[sign(abs(i)-abs(c))]
    return flags, sign(c), sign(i), larger, sign(d)


def reconstruct(root):
    counts = Counter()
    for key, _, _, _, _, (_, low, high) in joint.windows(root, rear=True):
        _, orig, _, lower, _, upper = key
        if not timing.common(key) or not orig[0] == lower[0] == upper[0] == 'Q':
            continue
        for arm, index in ARMS.items():
            state = pattern(low[0], high[0], low[index], high[index])
            require(state[0] == lower[index]+upper[index])
            counts[(arm, *state)] += 1
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]


def summarize(rows):
    prior, _, _ = timing.summarize(read(timing.TABLE))
    seen = set()
    controls = {arm: Counter() for arm in ARMS}
    out = {arm: Counter() for arm in ARMS}
    for r in rows:
        require(set(r) == set(FIELDS))
        arm, flags, c, i, large, d = key = tuple(r[k] for k in FIELDS[:-1])
        n = int(r['windows'])
        require(key not in seen and 0 < n <= prior['common_quiet'] and str(n) == str(r['windows']))
        seen.add(key)
        require(arm in ARMS and flags in ('QQ', 'QW', 'WQ', 'WW') and c in SIGNS and i in SIGNS and d in SIGNS)
        require(large in ('control', 'interaction', 'tie'))
        if large == 'tie':
            require((c == i == 'zero' and d == 'zero') or
                    ('zero' not in (c, i) and d == (c if c == i else 'zero')))
        else:
            require(d != 'zero' and d == (c if large == 'control' else i))
        require(flags != 'QW' or d == 'positive')
        require(flags != 'WQ' or d == 'negative')
        controls[arm][c] += n
        g = out[arm]
        g[flags] += n
        for field in ('control', 'interaction', 'larger', 'change'):
            k = field+'_'+r[field]
            g[k] += n
            if flags[0] != flags[1]:
                g['flip_'+k] += n
        if flags[0] != flags[1] and c == i:
            g['flip_reinforce'] += n
    require(controls['forward'] == controls['rear'])
    for arm, g in out.items():
        require(sum(controls[arm].values()) == prior['common_quiet'])
        require(g['QW'] == prior['upper_only_'+arm] and g['WQ'] == prior['lower_only_'+arm])
        require(g['WW']+g['QW'] == prior['upper_'+arm] and g['WW']+g['WQ'] == prior['lower_'+arm])
    return out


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
    for name, counts in summarize(read(args.write or TABLE)).items():
        print(name, dict(counts))


if __name__ == '__main__':
    main()
