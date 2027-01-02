"""Sensitivity of the timing-only decision to an incorrect common variance fraction."""
import csv
from itertools import product
from math import fsum
import sys

from .projection_age_decision import (
    ALPHA, COUNTS, DATA, DELAY_MS, FRACTIONS, NORMAL, SD_MS, Z, distance, histograms,
    published as reference_rows, read,
)


TABLE = DATA / 'projection_age_calibration.csv'


def probabilities(n, sd, assumed, actual):
    """Probabilities of declaring displacement under delay and under displacement."""
    planned = distance(n, sd, assumed)
    true = distance(n, sd, actual)
    # Both means use the same actual variance. Only the cutoff uses the assumed one.
    margin = Z * true / planned
    return NORMAL.cdf(-margin), NORMAL.cdf(true - margin)


def evaluate(freq, sd, assumed, actual):
    total = sum(freq)
    available = total - freq[0]
    if available <= 0:
        raise ValueError('no received observations')
    weighted = [(count, probabilities(n, sd, assumed, actual))
                for n, count in enumerate(freq) if n and count]
    result = {}
    for j, name in enumerate(('false', 'power')):
        expected = fsum(count*prob[j] for count, prob in weighted)
        result[f'conditional_{name}_pct'] = round(100*expected/available, 9)
        result[f'scheduled_{name}_pct'] = round(100*expected/total, 9)
    return result


def published():
    history = histograms(read(COUNTS))
    baseline = {(r['scheduled'], r['sd_ms'], r['shared_variance']): r for r in reference_rows()}
    rows = []
    for k, sd, assumed, actual in product(history, SD_MS, FRACTIONS, FRACTIONS):
        freq = history[k]
        values = evaluate(freq, sd, assumed, actual)
        if assumed == actual:
            earlier = baseline[k, sd, assumed]
            if any(abs(earlier[key]-value) > 1e-8 for key, value in values.items()):
                raise ValueError('incorrect matched calibration')
        rows.append(dict(scheduled=k, sequences=sum(freq), empty=freq[0], delay_ms=DELAY_MS,
                         sd_ms=sd, nominal_false_pct=100*ALPHA, assumed_common=assumed,
                         actual_common=actual, **values))
    return rows


if __name__ == '__main__':
    data = published()
    out = csv.DictWriter(sys.stdout, fieldnames=tuple(data[0]), lineterminator='\n')
    out.writeheader()
    out.writerows(data)
