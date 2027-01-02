"""Conditional test of additional report age, using only aggregate receipt counts."""
import argparse
import csv
from math import fsum, isfinite, sqrt
from pathlib import Path
from statistics import NormalDist
import sys


DATA = Path(__file__).resolve().parents[1] / 'docs' / 'metrics'
COUNTS = DATA / 'projection_age_counts.csv'
DECISIONS = DATA / 'projection_age_decision.csv'
REFERENCE = DATA / 'projection_time_information.csv'
HORIZONS = (4, 12)
FRACTIONS = (0., .5, 1.)
SD_MS = (25, 50, 100, 200, 500)
DELAY_MS = 100
ALPHA = .05
TARGET = .9
NORMAL = NormalDist()
Z = NORMAL.inv_cdf(1 - ALPHA)


def read(path):
    with path.open(encoding='utf8', newline='') as stream:
        return list(csv.DictReader(stream))


def counts_from_archive(path):
    """Private replay. The only result is a histogram of receipt counts per horizon."""
    from contextlib import closing
    import sqlite3
    import zlib

    hist = {k: [0]*(k+1) for k in HORIZONS}
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        rows = db.execute('SELECT received FROM passages').fetchall()
        if len(rows) != 9:
            raise ValueError('incomplete set of simulated passages')
        for packed, in rows:
            mask = zlib.decompress(packed)
            if len(mask) != 96*12 or max(mask) > 1:
                raise ValueError('invalid receipt mask')
            for k, freq in hist.items():
                for j in range(0, len(mask), k):
                    freq[sum(mask[j:j+k])] += 1
    return [dict(scheduled=k, received=n, sequences=total)
            for k, freq in hist.items() for n, total in enumerate(freq)]


def histograms(rows):
    counts = {}
    for row in rows:
        k, n, total = (int(row[key]) for key in ('scheduled', 'received', 'sequences'))
        if k not in HORIZONS or not 0 <= n <= k or total < 0 or (k, n) in counts:
            raise ValueError('invalid frequency')
        counts[k, n] = total
    if len(counts) != sum(k+1 for k in HORIZONS):
        raise ValueError('missing frequency')
    result = {k: tuple(counts[k, n] for n in range(k+1)) for k in HORIZONS}
    for k, freq in result.items():
        if sum(freq)*k != 9*96*12 or sum(n*a for n, a in enumerate(freq)) != 8744:
            raise ValueError('inconsistent schedule or receipt total')
    return result


def distance(n, sd, common, delay=DELAY_MS):
    if (not 1 <= n <= 12 or not isinstance(n, int) or not 0 <= common <= 1
            or not isfinite(sd) or sd <= 0 or not isfinite(delay) or delay <= 0):
        raise ValueError('invalid timing model')
    return delay/(sd*sqrt(common + (1-common)/n))


def rates(freq, sd, common, delay=DELAY_MS):
    """Return displacement declaration rate and symmetric accuracy, both per schedule."""
    total = sum(freq)
    terms = [(count, distance(n, sd, common, delay))
             for n, count in enumerate(freq) if n and count]
    power = fsum(count*NORMAL.cdf(d-Z) for count, d in terms)/total
    symmetric = (.5*freq[0] + fsum(count*NORMAL.cdf(.5*d) for count, d in terms))/total
    return power, symmetric


def verify_reference(hist, rows):
    """The earlier forced choice gives empty sequences probability one half."""
    seen = set()
    for r in rows:
        k, delay, sd = (int(r[key]) for key in ('receipts', 'lag_ms', 'sd_ms'))
        common = float(r['shared_variance'])
        key = k, delay, sd, common
        if (key in seen or k not in HORIZONS or delay not in (100, 500) or sd not in SD_MS
                or common not in FRACTIONS or (r['schedule'], r['contrast'], r['coordinates'])
                != ('received', 'velocity', 'xyz')):
            raise ValueError('unexpected reference condition')
        seen.add(key)
        freq = hist[k]
        totals = (sum(freq), freq[0], sum(n*a for n, a in enumerate(freq)))
        if totals != tuple(int(r[q]) for q in ('sequences', 'empty', 'observations')):
            raise ValueError('reference schedule mismatch')
        _, prob = rates(freq, sd, common, delay)
        if not abs(100*prob - float(r['timing_pct_mean'])) < 1e-8:
            raise ValueError('inconsistent reference probability')
    if len(seen) != len(HORIZONS)*2*len(SD_MS)*len(FRACTIONS):
        raise ValueError('incomplete reference')


def sd_limit(freq, common):
    """Largest marginal standard deviation attaining TARGET on this schedule mix."""
    if sum(freq[1:]) <= TARGET*sum(freq):
        raise ValueError('insufficient coverage')
    lo, hi = 0., DELAY_MS*sqrt(len(freq)-1)
    for _ in range(64):
        mid = (lo + hi)/2
        if rates(freq, mid, common)[0] >= TARGET:
            lo = mid
        else:
            hi = mid
    return lo


def calculate(hist):
    for k, freq in hist.items():
        coverage = 1 - freq[0]/sum(freq)
        for common in FRACTIONS:
            limit = sd_limit(freq, common)
            for sd in SD_MS:
                power, symmetric = rates(freq, sd, common)
                yield dict(scheduled=k, sequences=sum(freq), empty=freq[0], shared_variance=common,
                           sd_ms=sd, delay_ms=DELAY_MS, conditional_false_pct=100*ALPHA,
                           scheduled_false_pct=round(100*ALPHA*coverage, 9),
                           conditional_power_pct=round(100*power/coverage, 9),
                           scheduled_power_pct=round(100*power, 9),
                           symmetric_accuracy_pct=round(100*symmetric, 9),
                           target_pct=100*TARGET, max_sd_ms=round(limit, 9))


def published():
    hist = histograms(read(COUNTS))
    verify_reference(hist, read(REFERENCE))
    return list(calculate(hist))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--counts-from', type=Path, help='Private archive. Print aggregate frequencies only.')
    args = parser.parse_args()
    if args.counts_from:
        rows = counts_from_archive(args.counts_from)
        verify_reference(histograms(rows), read(REFERENCE))
    else:
        rows = published()
    writer = csv.DictWriter(sys.stdout, fieldnames=tuple(rows[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
