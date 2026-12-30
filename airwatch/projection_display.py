"""Signed distance estimates in windows selected by the original image warning."""
import numpy as np

from .distinct_study import read
from .projection_bearing_study import ARMS, SHAPE
from .projection_encounter import code_blocks
from .report_projection import CLOCKS, CUT
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,sky TEXT,profile TEXT,signature TEXT);
CREATE TABLE windows(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,code BLOB,
 signed_m BLOB,new_warning BLOB,PRIMARY KEY(id,clock,axis,shift)) WITHOUT ROWID;
"""


def summarize(profile, clock, arm, groups, current, base):
    axis, shift = arm
    target = shift if axis == 'right' else 0
    mask, code, signed = current
    mask0, before = base
    if (arm not in ARMS or code.ndim != 3 or code.shape[-1] != 3 or len(groups) != len(code)
            or any(v.shape != code.shape for v in (mask, signed, mask0, before))
            or not np.isin(code, (0, 1, 2)).all() or not np.isin(before, (0, 1, 2)).all()
            or np.isinf(signed).any() or np.any(np.isfinite(signed) & (code == 0))):
        raise ValueError('incompatible windows')
    if not shift and (np.any(mask0 != mask) or np.any(before != code)):
        raise ValueError('inconsistent control')
    raw = code == 2
    new = raw & (before == 1) & (mask0 == mask)
    conditions = {'all': code > 0, 'warned': raw, 'quiet': code == 1}
    if shift:
        conditions['new'] = new
    rows = []
    for subset, select in conditions.items():
        valid = select & np.isfinite(signed)
        x = signed[valid]
        absolute = np.abs(x-target)
        views = np.nonzero(valid)[0]
        g = np.asarray(groups)[views]
        means = [absolute[g == p].mean() for p in np.unique(g)]
        omit = [np.mean(means[:j]+means[j+1:]) for j in range(len(means))] if len(means) > 1 else []
        contribution = np.bincount(views, weights=absolute, minlength=len(groups))

        def stat(values, func=np.mean):
            return round(float(func(values)), 6) if len(values) else None

        rows.append(dict(profile=profile, clock=clock, axis=axis, shift_m=shift, subset=subset,
                         scheduled=code.size, unavailable=int((code == 0).sum()), selected=int(select.sum()),
                         missing=int(select.sum()-len(x)), estimates=len(x), contributing=len(means),
                         correct_sign=int((x*target > 0).sum()) if target else None,
                         wrong_sign=int((x*target < 0).sum()) if target else None,
                         zero_sign=int((x == 0).sum()) if target else None, at_least_25=int((np.abs(x) >= 25).sum()),
                         median_estimate_m=stat(x, np.median), median_abs_m=stat(absolute, np.median),
                         p90_abs_m=stat(absolute, lambda a: np.percentile(a, 90)), mae_m=stat(absolute),
                         equal_passage_mae_m=stat(means), omit_min_m=stat(omit, min), omit_max_m=stat(omit, max),
                         largest_error_share_pct=round(float(100*contribution.max()/absolute.sum()), 6)
                         if absolute.sum() > 0 else None))
    return new, rows


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.bearing) as bearing, read(a.projection) as src:
        parent = inherit(db, bearing, 'projection_bearing_v1',
                         dict(cut=CUT, units='m', arms=ARMS, reference='injected lateral displacement'),
                         ('projection_bearing', 'projection_bearing_study', 'report_projection', 'turn_study'))
        if parent['hashes']['source'] != meta(db)['hashes']['projection'] or CUT != 5.:
            raise ValueError('different source or threshold')
        shape = (SHAPE[0], 3)
        for profile in ('guarded', 'bundled'):
            views = bearing.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(views) != 55 or len(set(groups)) != 9:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for clock in CLOCKS:
                for arm in ARMS:
                    stop()
                    records = []
                    for i, *_ in views:
                        key = i, clock, *arm
                        mask, signed = bearing.execute(
                            'SELECT mask,signed_m FROM measurements WHERE id=? AND clock=? AND axis=? AND shift=?',
                            key).fetchone()
                        old, delta = src.execute(
                            'SELECT pairs,delta FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?', key).fetchone()
                        if old != mask:
                            raise ValueError('different reports')
                        m = unpack(mask, shape, 'u1')
                        code = code_blocks(m, unpack(delta, (*shape, 2), '<f8'))
                        records.append((m, code, unpack(signed, shape, '<f8')))
                    current = tuple(np.stack(x) for x in zip(*records, strict=True))
                    if arm == ('control', 0):
                        base = current[:2]
                    new, report = summarize(profile, clock, arm, groups, current, base)
                    rows.extend(report)
                    for view, (m, code, signed), flags in zip(views, records, new, strict=True):
                        db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?)',
                                   (view[0], clock, *arm, pack(m, 'u1'), pack(code, 'u1'),
                                    pack(signed, '<f8'), pack(flags, 'u1')))
            db.commit()
        if len(rows) != 152 or db.execute('SELECT count(*) FROM windows').fetchone()[0] != 2200:
            raise ValueError('incomplete study')


if __name__ == '__main__':
    execute(__doc__, 'projection_display_v1', ('projection', 'bearing'),
            ('projection_display', 'projection_bearing', 'projection_bearing_study', 'projection_encounter',
             'projection_anchors', 'report_projection', 'turn_study'), run)
