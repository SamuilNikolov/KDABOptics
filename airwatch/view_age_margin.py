"""Check the nominal decision margin against a realized change of image residual."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .report_projection import CUT
from .view_aspect import labels
from .view_geometry import CASES, PATHS, VIEWS, check, windows
from .view_lateral_age import ARMS, TIMING, classify


def margins(a, b):
    """Finite paired vectors only. Equality at the cutoff is a warning."""
    if a.shape != b.shape or a.ndim != 2 or a.shape[-1] != 2 or not (
            np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError('expected paired finite two-dimensional vectors')
    start = np.linalg.norm(a, axis=1)
    end = np.linalg.norm(b, axis=1)
    step = np.linalg.norm(b-a, axis=1)
    stable_warning = start-step >= CUT
    stable_quiet = start+step < CUT
    gained = (start < CUT) & (end >= CUT)
    lost = (start >= CUT) & (end < CUT)
    variable = ~(stable_warning | stable_quiet)
    changed = gained | lost
    if (changed & ~variable).any():
        raise ValueError('warning changed outside norm bound')
    return start, step, dict(stable_warning=stable_warning, stable_quiet=stable_quiet,
                             possible=variable, possible_unchanged=variable & ~changed,
                             gained=gained, lost=lost, changed=changed)


def describe(a, b, keep):
    path = np.nonzero(keep)[0]
    start, step, flags = margins(a[keep], b[keep])
    n = len(np.unique(path))
    out = dict(scheduled=keep.size, eligible=len(start), paths=n,
               **{k: int(v.sum()) for k, v in flags.items()})
    for label in ('possible', 'changed'):
        out[label+'_paths'] = len(np.unique(path[flags[label]]))
    for name, x in [('start', start), ('step', step)]:
        for stat, fn in [('min', np.min), ('median', np.median), ('max', np.max)]:
            out[name+'_'+stat] = round(float(fn(x)), 6) if len(x) else None
    expanded = np.zeros_like(keep)
    expanded[keep] = flags['changed']
    return out, expanded


def calculate():
    aspects = np.asarray([labels(i) for i in range(len(PATHS))])
    selected = [CASES.index(arm) for arm in ARMS]
    panels = []
    for condition in TIMING:
        frames = [windows(i, condition) for i in range(len(PATHS))]
        d, m = (np.stack(g, axis=1)[selected] for g in zip(*frames))
        ref, _, quiet, _, _ = classify(d, m)
        panels.append((ref, quiet, d))
    (m0, q0, nominal), (m1, q1, older) = panels
    common = q0 & q1 & (m0 == m1)
    speed = np.array([s for _, s, _ in PATHS])
    slower = (speed >= 32) & (speed <= 44)
    faster = (speed >= 72) & (speed <= 77)
    if not (slower ^ faster).all():
        raise ValueError('unclassified path')
    rows = []
    for group, use in [('all', slower | faster), ('32-44', slower), ('72-77', faster)]:
        eligible = common[use]
        for j, site in enumerate(VIEWS):
            any_change = np.zeros_like(eligible)
            for name, sign in [('opposed', 1), ('reinforced', -1)]:
                right = aspects[use, j, 0, None, None, None] == sign
                a, b = [np.where(right, d[2, use, j], d[1, use, j]) for d in (nominal, older)]
                info, changed = describe(a, b, eligible)
                any_change |= changed
                rows.append(dict(speed_mps=group, site=site, displacement=name, **info))
            no_change = eligible.any(axis=(1, 2)) & ~any_change.any(axis=(1, 2))
            for r in rows[-2:]:
                r['paths_unchanged_both'] = int(no_change.sum())
    return {'view_age_margin.csv': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for aggregate counts')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]/'docs/metrics'
    tables = calculate()
    if args.write:
        root = args.write
        root.mkdir(parents=True, exist_ok=False)
        for name, rows in tables.items():
            with (root/name).open('x', newline='', encoding='utf8') as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
    check(root, tables)
    print('Verified 12 threshold margin summaries.')
