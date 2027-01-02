"""Omit one candidate calibration aircraft after excluding the target. Times in ms."""
import argparse
from collections import Counter
import csv
from math import isnan, sqrt
from pathlib import Path
from statistics import median

from .projection_donor import TABLE as DONORS, verify
from .projection_pick import ROOT, read


TABLE = ROOT/'projection_omit.csv'
FIELDS = ('contributors', 'error_ms', 'half_gap_ms', 'corrections')


def require(ok):
    if not ok:
        raise ValueError('inconsistent calibration omission')


def options(values):
    """Leave a missing contributor missing. Omit a candidate, even if it had no estimate."""
    require(len(values) == 4)
    for t in values:
        require(t is None or (type(t) is int and -1000 <= t <= 1500 and t % 50 == 0))
    observed = sorted(t for t in values if t is not None)
    require(len(observed) >= 3)
    current = int(median(observed))
    alternatives = []
    for omit in range(4):
        kept = [v for i, v in enumerate(values) if i != omit and v is not None]
        alternatives.append(int(median(kept)) if len(kept) >= 3 else None)
    h = (observed[2]-observed[1])//2 if len(observed) == 4 else 0
    return (len(observed), current-500, h), alternatives


def outcomes(k, e, h):
    """The middle two values each become the median twice, including exact ties."""
    require(k in (3, 4) and h >= 0 and h % 25 == 0)
    require(-1500 <= e-h <= e+h <= 1000 and (e-h) % 50 == (e+h) % 50 == 0)
    if k == 3:
        require(h == 0)
        return (e, None, None, None)
    return (e-h, e-h, e+h, e+h)


def check_private(root):
    """Reconstruct calibration from other aircraft. No target passage enters the calculation."""
    from contextlib import ExitStack, closing
    import sqlite3
    from .projection_clock_audit import recover, decode
    with ExitStack() as stack:
        def db(name):
            path = (root/(name+'-v1.sqlite')).resolve(strict=True)
            return stack.enter_context(closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)))

        turns, motion, pool = map(db, ('turn', 'lag-motion', 'lag-pool'))
        expected = recover(turns, motion, pool)
        actors = dict(turns.execute('SELECT id, aircraft FROM turns ORDER BY id'))
        by_target = {}
        for target in sorted(set(actors.values())):
            t = next(i for i, k in actors.items() if k == target)
            data, = pool.execute("""SELECT group_ticks FROM calibration WHERE id=? AND
                        condition='pixel' AND method='joint' AND policy='median'""", (t,)).fetchone()
            rows = []
            for group, original in zip(decode(data, (4, 96), '<f4').T, expected[target][1], strict=True):
                values = [None if isnan(v) else int(100*float(v)) for v in group]
                require(all(isnan(v) or x == 100*float(v) for x, v in zip(values, group, strict=True)))
                key, revised = options(values)
                require(abs(1000*original - (key[1]+500)) < 1.e-8)
                require(Counter(None if v is None else v-500 for v in revised) == Counter(outcomes(*key)))
                rows.append((key, revised))
            by_target[target] = rows
    require(len(by_target) == 5)
    return by_target


def histogram(private):
    counts = Counter(key for rows in private.values() for key, _ in rows)
    return [dict(zip(FIELDS, (*key, n), strict=True)) for key, n in sorted(counts.items())]


def stats(x):
    return dict(n=len(x), mean_ms=sum(x)/len(x), mae_ms=sum(map(abs, x))/len(x),
                rms_ms=sqrt(sum(t*t for t in x)/len(x)),
                within_25ms=sum(abs(t) <= 25 for t in x), within_100ms=sum(abs(t) <= 100 for t in x))


def summarize(rows):
    expected = verify(read(DONORS))['pool']
    counts = Counter()
    seen = set()
    original, paired, omitted = [], [], []
    active, remaining = [], []
    gaps = Counter()
    straddling, extra = 0, 0
    for row in rows:
        require(set(row) == set(FIELDS))
        k, e, h, n = [int(row[f]) for f in FIELDS]
        key = k, e, h
        require(0 < n <= 480 and key not in seen)
        seen.add(key)
        estimates = outcomes(*key)
        good = [v for v in estimates if v is not None]
        require(sum(good) == len(good)*e)
        require(sum(map(abs, good)) == len(good)*max(abs(e), h))
        counts[k] += n
        original.extend([e]*n)
        paired.extend([e]*(n*len(good)))
        omitted.extend(good*n)
        if k == 4:
            active.extend([e]*(n*len(good)))
            remaining.extend(good*n)
            gaps[h] += n
            straddling += n*int(h > abs(e))
            extra += n*max(0, h-abs(e))
    require(counts == {3: expected['three_aircraft'], 4: expected['four_aircraft']})
    clock, = [r for r in read(ROOT/'projection_clock_audit.csv') if r['scope'] == 'target_exclusion']
    for k, v in stats(original).items():
        require(round(v, 6) == float(clock['measured' if k == 'n' else k]))
    require(sum(omitted) == sum(paired) and sum(map(abs, omitted))-sum(map(abs, paired)) == 4*extra)
    require(sum(x*x for x in omitted)-sum(x*x for x in paired) == 4*sum(n*h*h for h, n in gaps.items()))
    return dict(original=stats(original), paired=stats(paired), omitted=stats(omitted),
                scheduled=4*len(original), missing=4*len(original)-len(omitted),
                active_omissions=4*counts[4]+3*counts[3], already_missing=counts[3],
                active_paired=stats(active), active_omitted=stats(remaining),
                changed=sum(a != b for a, b in zip(paired, omitted, strict=True)),
                worse=sum(abs(a) < abs(b) for a, b in zip(paired, omitted, strict=True)),
                better=sum(abs(a) > abs(b) for a, b in zip(paired, omitted, strict=True)),
                straddling_pools=straddling, half_gap_counts=dict(sorted(gaps.items())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path)
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    require(not args.write or args.archives)
    if args.archives:
        rows = histogram(check_private(args.archives))
        summarize(rows)
        if args.write:
            with args.write.open('x', encoding='utf-8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=FIELDS, lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
        require([{k: str(v) for k, v in r.items()} for r in rows] == read(args.write or TABLE))
    print(summarize(read(args.write or TABLE)))


if __name__ == '__main__':
    main()
