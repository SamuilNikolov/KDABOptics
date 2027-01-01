"""Match response to two separate displacements across analytical sites and ages."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .view_geometry import CASES, PATHS, check, windows
from .view_panel_stats import decisions


TIMING = ('nominal', 'late100')
TREATMENTS = (('control', 0), ('along', 25), ('right', 25))
STATES = ('neither', 'forward', 'right', 'both')


def classify(delta, masks):
    """Axes are displacement, path, site, history and block, then residual component."""
    if len(masks) != 3 or delta.shape != (*masks.shape, 2):
        raise ValueError('control and both displacements required')
    (ok, ctrl), (_, forward), (_, right) = [decisions(d, m) for d, m in zip(delta, masks)]
    # Each comparison needs exactly the same reports at both sites and for all arms.
    reference = masks[0, :, 0].copy()
    same = (masks == reference[None, :, None]).all(axis=(0, 2))
    usable = ok.all(axis=1) & same
    quiet = usable & ~ctrl.any(axis=1)
    state = forward.astype(int) + 2*right
    return reference, usable, quiet, state[:, 0], state[:, 1]


def points(change, subset):
    n = int(subset.sum())
    return round(100*int(change[subset].sum())/n, 6) if n else None


def transitions(near, oblique, keep):
    """The difference is the change in (right minus forward), oblique minus near."""
    table = np.bincount((near*4+oblique)[keep], minlength=16).reshape(4, 4)
    a, b = table.sum(axis=1), table.sum(axis=0)
    gap = np.array([0, -1, 1, 0])
    change = gap[oblique]-gap[near]
    paths = np.flatnonzero(keep.any(axis=(1, 2)))
    leave = [points(change, keep & (np.arange(len(keep)) != i)[:, None, None]) for i in paths]
    valid = [x for x in leave if x is not None]
    gain = keep & ((near & 1) == 0) & ((oblique & 1) == 1)
    loss = keep & ((near & 1) == 1) & ((oblique & 1) == 0)
    totals = dict(eligible=int(table.sum()), paths=len(paths),
                  near_forward=int(a[1]+a[3]), near_right=int(a[2]+a[3]),
                  oblique_forward=int(b[1]+b[3]), oblique_right=int(b[2]+b[3]),
                  forward_gain=int(gain.sum()), forward_loss=int(loss.sum()),
                  gain_right_retained=int(table[2, 3]), gain_right_lost=int(table[2, 1]),
                  gain_right_absent=int(table[0, 1]), gain_right_added=int(table[0, 3]),
                  gap_change_pp=points(change, keep), empty_omissions=len(leave)-len(valid),
                  omit_low_pp=min(valid, default=None), omit_high_pp=max(valid, default=None))
    return totals, table, gain


def summarize(first, second):
    if first[0].shape != second[0].shape:
        raise ValueError('timings must share the scheduled panel')
    common = first[2] & second[2] & (first[0] == second[0])
    results, cells = [], []
    for level in ('within_age', 'both_ages'):
        paired = []
        for timing, (_, usable, quiet, near, oblique) in zip(TIMING, (first, second)):
            keep = quiet if level == 'within_age' else common
            row, table, gain = transitions(near, oblique, keep)
            label = dict(scope=level, condition=timing)
            results.append(dict(**label, scheduled=keep.size, matched=int(usable.sum()),
                                quiet=int(quiet.sum()), **row, gain_shared=None, gain_unique=None))
            for i, current in enumerate(STATES):
                for j, other in enumerate(STATES):
                    cells.append(dict(**label, near=current, oblique=other, windows=int(table[i, j])))
            paired.append(gain)
        if level == 'both_ages':
            shared = int((paired[0] & paired[1]).sum())
            for row in results[-2:]:
                row.update(gain_shared=shared, gain_unique=row['forward_gain']-shared)
    return {'view_direction.csv': results, 'view_direction_cells.csv': cells}


def calculate():
    selected = [CASES.index(arm) for arm in TREATMENTS]
    inputs = []
    for timing in TIMING:
        paths = [windows(i, timing) for i in range(len(PATHS))]
        inputs.append(classify(*(np.stack(values, axis=1)[selected] for values in zip(*paths))))
    return summarize(*inputs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for aggregate tables')
    args = parser.parse_args()
    directory = Path(__file__).resolve().parents[1]/'docs/metrics'
    tables = calculate()
    if args.write:
        directory = args.write
        directory.mkdir(parents=True, exist_ok=False)
        for name, rows in tables.items():
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
    check(directory, tables)
    print('Verified four paired summaries and 64 transition counts.')
