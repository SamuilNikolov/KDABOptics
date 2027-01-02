"""Rescore the public analytical panel after omitting shared image requests."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import view_geometry as geo
from .projection_frame_support import METRICS
from .view_gaps import AGES, GAPS, LIMITS, PATHS, RADII, TABLE, VIEWS, checked, limits, masks, require
from .view_localization import window


def rescore(lens, reports, image, received, missing):
    """Apply a separate four-bit omission pattern to each block of all histories."""
    require(len(missing) == 3 and all(type(m) is int and m in masks(2) for m in missing))
    omitted = (np.array(missing)[:, None] & [1, 2, 4, 8]).reshape(12) != 0
    code = np.where(omitted, 2, ~received).astype('u1')
    delta, indices, _, _ = geo.evaluate(lens, reports, image, code)
    expected = ((received & ~omitted).reshape(len(received), 3, 4)*[1, 2, 4, 8]).sum(axis=2)
    require(delta.shape == (2, len(received), 3, 2) and (indices == expected).all())
    require((np.isfinite(delta) == geo_support(expected)[None, :, :, None]).all())
    return delta, indices[0]


def geo_support(indices):
    return np.array([i.bit_count() >= 2 for i in range(16)])[indices]


def scores(delta, indices):
    """The radius-one calculation also returns the radius-zero decisions."""
    result = np.zeros((*indices.shape, 2, len(LIMITS)), dtype=bool)
    for i, j in zip(*np.nonzero(geo_support(indices)), strict=True):
        x, y = (tuple(map(float, v)) for v in delta[:, i, j])
        w = window(x, y, 1)
        result[i, j, 0] = True, True, w.control, w.control, w.new, w.new
        result[i, j, 1] = True, True, w.control_always, w.control_possible, w.new_always, w.new_possible
    return result


def site_counts(lens, reports, image, received, verify=None):
    """Evaluate the same mask on all blocks, then optimize the blocks separately."""
    totals = {r: {} for r in RADII}
    for mask in masks(2):
        delta, indices = rescore(lens, reports, image, received, (mask,)*3)
        decisions = scores(delta, indices)
        if verify is not None:
            verify(lens, reports, image, received, mask, delta, indices, decisions)
        aggregate = decisions.sum(axis=0)
        for radius in RADII:
            totals[radius][mask] = [dict(zip(LIMITS, map(int, row), strict=True))
                                    for row in aggregate[:, radius]]
    result = {}
    for radius in RADII:
        for gaps in GAPS:
            values, choices = limits(totals[radius], gaps)
            if radius == 0:
                # Replay an attaining triple of masks for each separate endpoint.
                for field, triple in choices.items():
                    delta, indices = rescore(lens, reports, image, received, triple)
                    ok = geo_support(indices)
                    control, shifted = np.linalg.norm(delta, axis=-1) >= 5
                    flags = dict(usable=ok, control=ok & control, new=ok & ~control & shifted)
                    require(values[field] == int(flags[field.split('_')[0]].sum()))
            result[radius, gaps] = values
    return result


def calculate(verify=None):
    selected = [geo.CASES.index(('control', 0)), geo.CASES.index(('along', 25))]
    require(len(geo.PATHS) == len(PATHS) and geo.VIEWS == VIEWS and geo.DRAWS == 96)
    rows = []
    for path in PATHS:
        xyz, lenses = geo.geometry(path-1)
        draws = geo.noise(geo.SEED_OFFSET+path-1)
        for age in AGES:
            all_reports, optical = geo.trial(xyz, draws, age)
            require((optical == xyz[75:435:30]).all())
            for site, lens in zip(VIEWS, lenses, strict=True):
                image, visible = lens.project(optical)
                require(visible.all())
                result = site_counts(lens, all_reports[selected], image, draws.retained, verify)
                for (radius, gaps), values in result.items():
                    rows.append(dict(condition=age, path=path, view=site, radius=radius,
                                     gaps=gaps, scheduled=3*geo.DRAWS, **values))
    checked(rows)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for public path totals')
    args = parser.parse_args()
    rows = calculate()
    name = TABLE+'.csv'
    directory = METRICS
    if args.write is not None:
        directory = args.write
        directory.mkdir(parents=True, exist_ok=False)
        with (directory/name).open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    geo.check(directory, {name: rows})
    print('Verified', len(rows), 'path aggregates and all exact-image extrema.')


if __name__ == '__main__':
    main()
