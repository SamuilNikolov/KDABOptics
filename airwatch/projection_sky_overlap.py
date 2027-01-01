"""Audit recurrence in the five archived renderings without rerunning the detector."""
import argparse
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .projection_sky import ARMS, PROFILES, SKIES, compare
from .projection_sky_study import panel
from .trial_archive import meta


def fraction(x, n):
    return round(int(x)/int(n), 8) if n else None


def represented(keep, groups):
    return np.unique(groups[keep.any(axis=(1, 2))])


def recurrence(events, keep, groups):
    """Count settings per eligible window. A passage omission removes all its views."""
    retained = represented(keep, groups)
    n = int(keep.sum())
    counts = events.sum(axis=0)
    hist = np.bincount(counts[keep], minlength=len(SKIES)+1)
    every = keep & (counts == len(SKIES))
    rates = []
    for group in retained:
        other = groups != group
        rate = fraction(every[other].sum(), keep[other].sum())
        if rate is not None:
            rates.append(rate)
    return dict(eligible=n, eligible_passages=len(retained),
                **{f'in_{j}': int(h) for j, h in enumerate(hist)},
                occurrences=int(counts[keep].sum()),
                every_passages=len(represented(every, groups)),
                every_per_schedule=fraction(hist[-1], keep.size),
                every_per_eligible=fraction(hist[-1], n),
                empty_omissions=len(retained)-len(rates),
                omit_low=min(rates, default=None), omit_high=max(rates, default=None))


def summarize(mask, codes, slots, status, groups, seeds):
    """Use only the reports in each mask to compare exposure indices."""
    if len(mask) != len(SKIES):
        raise ValueError('need all five settings')
    earlier = list(compare(mask, codes, slots, status, groups, seeds))
    usable = (codes[:, 0] != 0).all(axis=0)
    same = usable & (mask == mask[0]).all(axis=0)
    times = slots.reshape(*mask.shape, 4)
    different = (times != times[0]) & ((mask[..., None] & [1, 2, 4, 8]) != 0)
    aligned = same & ~different.any(axis=(0, 4))
    quiet = aligned & (codes[:, 0] == 1).all(axis=0)
    support = dict(scheduled=usable.size, passages=len(np.unique(groups)))
    for name, keep in [('all_usable', usable), ('all_reports', same),
                       ('all_times', aligned), ('all_quiet_times', quiet)]:
        support[name] = int(keep.sum())
        support[name+'_passages'] = len(represented(keep, groups))
        if any(row[name] != support[name] for _, row in earlier):
            raise ValueError('inconsistent matched support')
    events = {arm: codes[:, j] == 2 for j, arm in enumerate(ARMS)}
    events['right_without_forward', 25] = events['right', 25] & ~events['along', 25]
    for (axis, shift), pattern in events.items():
        keep = quiet if shift else aligned
        result = recurrence(pattern, keep, groups)
        if (axis, shift) in ARMS:
            marginals = [r['all_timed_response'] for _, r in earlier
                         if (r['axis'], r['shift_m']) == (axis, shift)]
            if marginals != pattern[:, keep].sum(axis=1).tolist():
                raise ValueError('different warning counts by setting')
        yield dict(axis=axis, shift_m=shift, **support, **result)


def audit(source, proof):
    """Accept only an intact, read-only parent with the published marginal counts."""
    original = Path(__file__).resolve().parents[1]/'docs/metrics/projection_sky.csv'
    receipt = json.loads(proof.read_text(encoding='utf-8'))
    if (receipt['study'] != 'projection_sky_v1' or digest(source) != receipt['source']
            or digest(original) != receipt['csv']):
        raise ValueError('source or published summary differs from parent receipt')
    with read(source) as db:
        prior = meta(db)
        settings = prior['settings']
        if (prior['study'] != receipt['study'] or settings['clock'] != 'shared'
                or settings['cut'] != 5 or settings['codes'] != ['missing', 'quiet', 'warning']
                or tuple(map(tuple, settings['arms'])) != ARMS
                or tuple(settings['skies']) != SKIES or tuple(settings['profiles']) != PROFILES):
            raise ValueError('unexpected scoring conditions')
        ids = {(p, s, c): i for i, p, s, c in db.execute('SELECT id,profile,sky,config FROM views')}
        configs = sorted({c for p, s, c in ids})
        if len(configs) != 11 or len(ids) != 110:
            raise ValueError('incomplete recording grid')
        rows = []
        for profile in PROFILES:
            grid = [[ids[profile, s, c] for c in configs] for s in SKIES]
            for result in summarize(*panel(db, grid)):
                rows.append(dict(profile=profile, clock='shared', **result))
    if digest(source) != receipt['source']:
        raise ValueError('parent changed during audit')
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('receipt', type=Path)
    parser.add_argument('csv', type=Path)
    args = parser.parse_args()
    if args.csv.suffix != '.csv' or args.csv.exists():
        parser.error('specify a fresh CSV path')
    write(args.csv, audit(args.source, args.receipt))
