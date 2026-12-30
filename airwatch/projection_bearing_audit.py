"""Count how strongly sign errors cluster, without publishing any recording identifiers."""
import argparse
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .trial_archive import meta
from .turn_study import unpack


def check(db, parent):
    groups = {}
    for i, p, profile, clock, shift, mask, signed in db.execute(
            "SELECT id,passage,profile,clock,shift,mask,signed_m FROM measurements "
            "JOIN views USING(id) WHERE axis='right' ORDER BY id"):
        old, flags = parent.execute('SELECT pairs,audit FROM trials JOIN checks USING(id,clock) '
                                    "WHERE id=? AND clock=? AND axis='right' AND shift=?",
                                    (i, clock, shift)).fetchone()
        if old != mask:
            raise ValueError('unexpected packet membership')
        contributing = (unpack(mask, (96, 3), 'u1')[..., None] & [1, 2, 4, 8]) != 0
        codes = unpack(flags, (96, 3, 4), 'u1')
        if np.any(~np.isin(codes[contributing], [1, 2])):
            raise ValueError('missing reference or outside field')
        flagged = ((codes == 2) & contributing).any(axis=-1)
        x = unpack(signed, (96, 3), '<f8')
        use = np.isfinite(x)
        wrong = use & (x*shift < 0.)
        groups.setdefault((profile, clock, shift), []).append(
            (p, int(use.sum()), int((x == 0.).sum()), int(wrong.sum()), int((wrong & flagged).sum()),
             int((use & flagged).sum()), float(abs(x[use]-shift).sum()), float(abs(x[wrong]-shift).sum())))
    if len(groups) != 16:
        raise ValueError('expected two profiles, four timing settings and two signs')
    for (profile, clock, shift), items in sorted(groups.items()):
        if len(items) != 55 or len({r[0] for r in items}) != 9:
            raise ValueError('incomplete panel')
        bad = [r for r in items if r[3] > 0]
        _, n, zero, errors, both, flagged, total, subtotal = map(sum, zip(*items, strict=True))
        yield dict(profile=profile, clock=clock, shift_m=shift, usable=n, zero=zero,
                   wrong_sign=errors, affected_recordings=len(bad), affected_passages=len({r[0] for r in bad}),
                   max_per_recording=max(r[3] for r in items), flagged=flagged, wrong_and_flagged=both,
                   abs_error_sum_m=round(total, 6), wrong_abs_error_sum_m=round(subtotal, 6))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'bearing', 'csv'):
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    if a.csv.exists() or a.csv.suffix != '.csv':
        parser.error('fresh CSV destination required')
    with read(a.bearing) as db, read(a.source) as parent:
        root = meta(db)
        if root['study'] != 'projection_bearing_v1' or root['hashes']['source'] != digest(a.source):
            raise ValueError('wrong source archive')
        write(a.csv, list(check(db, parent)))
