"""Descriptive omission ranges on the paired 6 x 16 timing design and repeated passages."""
import argparse
import csv
from pathlib import Path
import sqlite3

import numpy as np


def decoded(blob, shape, dtype):
    import zlib
    return np.frombuffer(zlib.decompress(blob), dtype=dtype).reshape(shape)


def omitted(values, axis):
    """Delete the same slot across all other dimensions before computing the fraction."""
    if values.ndim != 4 or axis not in (0, 1, 2) or values.shape[axis] < 2:
        raise ValueError('need multiple levels of each factor')
    if not np.isfinite(values).all():
        raise ValueError('all scheduled opportunities must have a count')
    return np.array([100.*np.delete(values, j, axis=axis).mean() for j in range(values.shape[axis])])


def rows(root):
    with sqlite3.connect(root.resolve().as_uri()+'?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        data = db.execute("""SELECT passage,id,axis,shift,mask,measured,reference
          FROM decisions JOIN views USING(id)
          WHERE profile='guarded' AND clock='shared' ORDER BY id,axis,shift""").fetchall()
    if len(data) != 275:
        raise ValueError('incomplete panel')
    cases = {}
    groups = {}
    for g, i, axis, m, mask, obs, ref in data:
        if groups.setdefault(i, g) != g:
            raise ValueError('passage changed')
        flags = []
        for blob in (obs, ref):
            d = decoded(blob, (6, 16, 3, 2), '<f8')
            flags.append(np.linalg.norm(d, axis=-1) >= 5.)
        cases.setdefault((axis, m), {})[i] = (decoded(mask, (6, 16, 3), 'u1'), *flags)
    if len(groups) != 55 or len(set(groups.values())) != 9 or len(cases) != 5:
        raise ValueError('unexpected design')
    bits = np.array([n.bit_count() for n in range(16)])

    def blocks(case):
        return tuple(np.stack(x) for x in zip(*(cases[case][i] for i in groups), strict=True))

    control, old, baseline = blocks(('control', 0))
    passage = np.array(list(groups.values()))
    for axis, m in cases:
        mask, measured, reference = blocks((axis, m))
        common = (bits[mask] >= 2) & (mask == control)
        obs = common & measured & ~old if m else measured
        ref = common & reference & ~baseline if m else reference
        for measure, x in [('measured', obs), ('reference', ref), ('difference', ref.astype(int)-obs)]:
            # One equal-weight cell per passage for passage deletion. Use pooled
            # scheduled windows when deleting a calibration index instead.
            balanced = np.stack([x[passage == g].mean(0) for g in np.unique(passage)])
            for j, factor in enumerate(('passage', 'donor_image_index', 'donor_report_index')):
                sample = balanced if j == 0 else x
                bounds = omitted(sample, j)
                yield dict(axis=axis, shift_m=m, endpoint='new' if m else 'warning',
                           measure=measure, omitted_factor=factor, levels=len(bounds),
                           weighting='equal_passage' if j == 0 else 'scheduled',
                           full=round(float(sample.mean()*100), 6),
                           low=round(float(bounds.min()), 6), high=round(float(bounds.max()), 6))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive', type=Path)
    p.add_argument('output', type=Path)
    a = p.parse_args()
    result = list(rows(a.archive))
    with a.output.open('x', newline='', encoding='utf8') as f:
        writer = csv.DictWriter(f, fieldnames=list(result[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(result)
