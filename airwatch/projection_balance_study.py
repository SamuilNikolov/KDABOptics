"""Check the public accounting directly against private simulated report memberships."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np

from .projection_balance import CASES, published
from .projection_concentration_study import open_archive, study, unpack


def decode(delta, pairs):
    x, y = unpack(delta, '<f8', 288, 2).T
    mask = unpack(pairs, 'u1', 288)
    if mask.max() > 15:
        raise ValueError('invalid report mask')
    valid = np.array([i.bit_count() >= 2 for i in range(16)])[mask]
    for v in (x, y):
        if not (np.isfinite(v[valid]).all() and np.isnan(v[~valid]).all()):
            raise ValueError('inconsistent residuals')
    return mask, valid, np.hypot(x, y) >= 5


def compare(original, displaced):
    m0, a, c = original
    md, b, d = displaced
    matched = a & b & (m0 == md)
    changed = a & b & (m0 != md)
    one, two = a & ~b, b & ~a
    quantities = dict(original=c, displaced=d, gain=matched & ~c & d, loss=matched & c & ~d,
                      both=matched & c & d, matched=matched, original_only=one, displaced_only=two,
                      changed=changed, original_only_warned=one & c, displaced_only_warned=two & d,
                      unmatched_original=c & ~matched, unmatched_displaced=d & ~matched,
                      changed_original=c & changed, changed_displaced=d & changed)
    return {k: int(v.sum()) for k, v in quantities.items()}


def verify(db):
    if study(db) != 'report_projection_v1':
        raise ValueError('unexpected archive')
    expected = published()
    totals = {k: Counter() for k in expected}
    panels = Counter()
    for profile, clock, key in db.execute("""SELECT DISTINCT profile,clock,id
            FROM views JOIN trials USING(id) ORDER BY profile,clock,id"""):
        panels[profile, clock] += 1
        rows = db.execute('SELECT axis,shift,delta,pairs FROM trials WHERE id=? AND clock=?',
                          (key, clock)).fetchall()
        if len(rows) != len(CASES) or {(axis, m) for axis, m, _, _ in rows} != CASES:
            raise ValueError('unexpected conditions')
        original, = [decode(x, y) for axis, _, x, y in rows if axis == 'control']
        for axis, m, x, y in rows:
            totals[profile, clock, axis, m].update(compare(original, decode(x, y)))
    if len(panels) != 8 or set(panels.values()) != {55}:
        raise ValueError('incomplete panel')
    for key, counts in totals.items():
        if any(expected[key][k] != n for k, n in counts.items()):
            raise ValueError('different warning counts')
    return len(totals), sum(panels.values())*len(CASES)*288


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    with open_archive(parser.parse_args().archive) as source:
        conditions, windows = verify(source)
    print(f'Checked {conditions} conditions and {windows:,} scheduled windows.')
