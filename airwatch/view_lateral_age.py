"""Pair opposite lateral shifts under nominal and additional report age at two sites."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .view_aspect import labels
from .view_direction import TIMING, points
from .view_geometry import CASES, PATHS, VIEWS, check, windows
from .view_panel_stats import decisions


ARMS = (('control', 0), ('right', -25), ('right', 25))


def classify(delta, masks):
    """Keep the original report membership. Never re-score a reduced set of reports."""
    if len(masks) != len(ARMS) or delta.shape != (*masks.shape, 2):
        raise ValueError('control and both lateral displacements required')
    (ok, control), (_, left), (_, right) = [decisions(x, m) for x, m in zip(delta, masks)]
    reference = masks[0, :, 0].copy()
    same = (masks == reference[None, :, None]).all(axis=(0, 2))
    usable = same & ok.all(axis=1)
    quiet = usable & ~control.any(axis=1)
    return reference, usable, quiet, left, right


def changes(nominal, older, keep):
    """Transitions under additional age for one displacement on a fixed set."""
    return dict(nominal=int(nominal[keep].sum()), older=int(older[keep].sum()),
                persistent=int((keep & nominal & older).sum()),
                absent=int((keep & ~nominal & ~older).sum()),
                gained=int((keep & ~nominal & older).sum()),
                lost=int((keep & nominal & ~older).sum()),
                change_pp=points(older.astype(int)-nominal, keep))


def difference(opposed, reinforced, keep):
    """Change in the opposed direction less change in the reinforced direction."""
    value = (opposed[1].astype(int)-opposed[0])-(reinforced[1].astype(int)-reinforced[0])
    n = keep.sum(axis=(1, 2))
    sums = (value*keep).sum(axis=(1, 2))
    rates = 100.*sums[n > 0]/n[n > 0]
    means = [round(float(np.delete(rates, i).mean()), 6) for i in range(len(rates)) if len(rates) > 1]
    return dict(pooled_pp=points(value, keep),
                equal_path_pp=round(float(rates.mean()), 6) if len(rates) else None,
                lower=int((rates < 0).sum()), tied=int((rates == 0).sum()), higher=int((rates > 0).sum()),
                empty_omissions=len(rates)-len(means),
                omit_low_pp=min(means, default=None), omit_high_pp=max(means, default=None))


def summarize(first, second, aspects):
    """One sign per path and site, independent of report errors and warning outcomes."""
    if (first[0].shape != second[0].shape or aspects.shape != (len(first[0]), 2, 2)
            or not np.isin(aspects, (-1, 1)).all()
            or not np.array_equal(aspects[:, 0, 1], aspects[:, 1, 1])):
        raise ValueError('missing or inconsistent aspect labels')
    matched = first[1] & second[1] & (first[0] == second[0])
    keep = matched & first[2] & second[2]
    radial = aspects[:, 0, 1]
    counts, estimates = [], []
    for group, mask in [('all', radial != 0), ('approach', radial < 0), ('recession', radial > 0)]:
        retained = keep[mask]
        for j, site in enumerate(VIEWS):
            direction = aspects[mask, j, 0]
            use_right = direction[:, None, None] > 0
            left = [panel[3][mask, j] for panel in (first, second)]
            right = [panel[4][mask, j] for panel in (first, second)]
            opposed = [np.where(use_right, r, l) for l, r in zip(left, right)]
            reinforced = [np.where(use_right, l, r) for l, r in zip(left, right)]
            info = dict(group=group, site=site, scheduled=retained.size,
                        matched=int(matched[mask].sum()), quiet_nominal=int(first[2][mask].sum()),
                        quiet_older=int(second[2][mask].sum()), eligible=int(retained.sum()),
                        paths=int(mask.sum()), contributing=int(retained.any(axis=(1, 2)).sum()),
                        right_opposed_paths=int((direction > 0).sum()))
            estimates.append(dict(**info, **difference(opposed, reinforced, retained)))
            for label, flags in [('left', left), ('right', right), ('opposed', opposed),
                                 ('reinforced', reinforced)]:
                counts.append(dict(**info, displacement=label,
                                   nominal_own=int(flags[0][first[2][mask]].sum()),
                                   older_own=int(flags[1][second[2][mask]].sum()),
                                   **changes(*flags, retained)))
    return {'view_lateral_age.csv': counts, 'view_lateral_age_difference.csv': estimates}


def calculate():
    aspects = np.asarray([labels(i) for i in range(len(PATHS))])
    selected = [CASES.index(arm) for arm in ARMS]
    panels = []
    for condition in TIMING:
        passes = [windows(i, condition) for i in range(len(PATHS))]
        panels.append(classify(*(np.stack(values, axis=1)[selected] for values in zip(*passes))))
    return summarize(*panels, aspects)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for aggregate tables')
    args = parser.parse_args()
    folder = Path(__file__).resolve().parents[1]/'docs/metrics'
    tables = calculate()
    if args.write:
        folder = args.write
        folder.mkdir(parents=True, exist_ok=False)
        for name, rows in tables.items():
            with (folder/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
    check(folder, tables)
    print('Verified 24 lateral comparisons and six paired differences.')
