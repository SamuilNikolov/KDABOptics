"""Recompute the image-error bounds from public analytical trajectories with NumPy."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import view_geometry as geo
from .projection_frame_support import METRICS, read
from .view_localization import CUT, RADII, Window, require, window
from .view_panel_stats import CUT as VIEW_CUT, VIEWS, contrast, counts, paired


def baseline(condition, flags):
    """Match the two published tables, including the paired and common subsets."""
    difference, _ = contrast(flags, np.arange(10) % 5)
    for name, rows in (('view_geometry', counts(flags)), ('view_geometry_contrast', [difference])):
        original = [row for row in read(name) if (row['condition'], row['axis'], row['shift_m'])
                    == (condition, 'along', '25')]
        expected = [dict(condition=condition, axis='along', shift_m='25',
                         **{k: str(v) for k, v in row.items()}) for row in rows]
        require(original == expected)


def calculate(verify=None):
    """Return one aggregate per path, timing, site and radius. Never export histories."""
    require(CUT == VIEW_CUT and VIEWS == ('near', 'oblique') and len(geo.PATHS) == 10)
    k = geo.CASES.index(('along', 25))
    require(geo.CASES[0] == ('control', 0))
    reference = None
    rows = []
    for condition in ('nominal', 'late100'):
        series = [geo.windows(i, condition) for i in range(10)]
        d, m = (np.stack(group, axis=1) for group in zip(*series))
        if reference is None:
            reference = m[0, :, :1]
        require(m.shape == (len(geo.CASES), 10, 2, 96, 3) and np.all(m[[0, k]] == reference))
        flags = paired(d[0], m[0], d[k], m[k])
        baseline(condition, flags)
        for i in range(10):
            for j, site in enumerate(VIEWS):
                ok = flags['paired'][i, j]
                indices = np.flatnonzero(ok)
                totals = np.zeros((len(RADII), len(Window._fields)), dtype=int)
                for pos, a, b in zip(indices, d[0, i, j][ok], d[k, i, j][ok], strict=True):
                    x, y = tuple(map(float, a)), tuple(map(float, b))
                    previous = None
                    for slot, r in enumerate(RADII):
                        result = window(x, y, r)
                        if verify is not None:
                            verify(x, y, r, result)
                        require(result.control == flags['control_warning'][i, j].flat[pos]
                                and result.new == flags['new'][i, j].flat[pos])
                        if previous is not None:
                            require(result.control_always <= previous.control_always
                                    and result.control_possible >= previous.control_possible
                                    and result.new_always <= previous.new_always
                                    and result.new_possible >= previous.new_possible
                                    and result.separate_possible >= previous.separate_possible)
                        previous = result
                        totals[slot] += result
                for r, values in zip(RADII, totals, strict=True):
                    rows.append(dict(condition=condition, path=i+1, view=site, radius_x100=int(100*r),
                                     scheduled=ok.size, supported=len(indices),
                                     **Window(*map(int, values))._asdict()))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for the aggregate table')
    args = parser.parse_args()
    rows = calculate()
    directory = METRICS
    if args.write is not None:
        directory = args.write
        directory.mkdir(parents=True, exist_ok=False)
        with (directory/'view_localization.csv').open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    geo.check(directory, {'view_localization.csv': rows})
    print('Verified', len(rows), 'rows against analytical projections and both zero-error tables.')


if __name__ == '__main__':
    main()
