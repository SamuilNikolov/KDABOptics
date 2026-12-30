"""Exploratory paired latency changes for exact camera positions on the ten new paths."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .view_geometry import CASES, PATHS, VIEWS, check, windows
from .view_panel_stats import paired


def transitions(base, late, common):
    if (base.shape != late.shape or base.shape != common.shape or base.ndim != 3
            or any(t.dtype.kind != 'b' for t in (base, late, common))):
        raise ValueError('a decision is required per flight, history and window')
    added = ~base & late
    removed = base & ~late
    delta = added.sum((1, 2))-removed.sum((1, 2))
    return dict(flights=len(base), scheduled=base.size, nominal=int(base.sum()), delayed=int(late.sum()),
                gained=int(added.sum()), lost=int(removed.sum()),
                difference_pp=round(100.*int(delta.sum())/base.size, 6),
                more=int((delta > 0).sum()), same=int((delta == 0).sum()), fewer=int((delta < 0).sum()),
                common_quiet=int(common.sum()), common_nominal=int((base & common).sum()),
                common_delayed=int((late & common).sum()))


def calculate():
    inputs = []
    for condition in ('nominal', 'late100'):
        items = [windows(i, condition) for i in range(len(PATHS))]
        delta, masks = (np.stack(group, axis=1) for group in zip(*items))
        inputs.append((delta, masks))
    speeds = np.array([s for _, s, _ in PATHS])
    groups = {'all': np.ones(len(PATHS), bool), '32-44': (32 <= speeds) & (speeds <= 44),
              '72-77': (72 <= speeds) & (speeds <= 77)}
    if not np.all(groups['32-44'] ^ groups['72-77']):
        raise ValueError('speed grouping no longer exhaustive')
    rows = []
    for k, (axis, m) in enumerate(CASES):
        if axis != 'along':
            continue
        base, late = [paired(d[0], a[0], d[k], a[k]) for d, a in inputs]
        common = base['quiet'] & late['quiet'] & (inputs[0][1][0] == inputs[1][1][0])
        for j, view in enumerate(VIEWS):
            for name, flights in groups.items():
                def subset(values):
                    return values[flights, j]
                row = transitions(subset(base['new']), subset(late['new']), subset(common))
                for label, flags in zip(('nominal', 'delayed'), (base, late)):
                    row[label+'_control'] = int(subset(flags['control_warning']).sum())
                    row[label+'_usable'] = int(subset(flags['control_usable']).sum())
                rows.append(dict(view=view, shift_m=m, speed_mps=name, **row))
    return {'view_geometry_lag.csv': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional existing folder for a new aggregate CSV')
    args = parser.parse_args()
    directory = Path(__file__).resolve().parents[1]/'docs'/'metrics'
    tables = calculate()
    if args.write:
        directory = args.write
        for name, rows in tables.items():
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
    check(directory, tables)
    print('Verified paired analytical timing counts for all flight groups.')
