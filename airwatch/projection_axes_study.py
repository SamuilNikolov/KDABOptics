"""Reapply the common cutoff to signed image components on fixed support."""
import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS
from .projection_axes import ARMS, CUT, MISSING, RULES, flags, summarize
from .report_projection import CLOCKS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE warnings(id INTEGER REFERENCES views, clock TEXT, masks BLOB, measured BLOB,
 reference BLOB, report BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
SOURCES = ('source', 'projection_terms', 'projection_terms_study', 'projection_anchors',
           'projection_anchors_study', 'report_projection', 'pixel_clock', 'turn_study')
FIELDS = ('masks', 'measured', 'reference', 'report')


def replay(anchors, terms, i, name):
    form = DRAWS*3
    rows = []
    for arm in ARMS:
        b, x, y = anchors.execute("""SELECT mask,measured,reference FROM decisions
            WHERE id=? AND clock=? AND axis=? AND shift=?""", (i, name, *arm)).fetchone()
        mask = unpack(b, (form,), 'u1')
        rows.append((mask, unpack(x, (form, 2), '<f8'), unpack(y, (form, 2), '<f8')))
    mask, measured, reference = (np.stack(t) for t in zip(*rows, strict=True))
    b, raw = terms.execute('SELECT mask,terms FROM components WHERE id=? AND clock=?', (i, name)).fetchone()
    a, m, d = unpack(raw, (3, form, 2), '<f8')
    np.testing.assert_array_equal(mask[0], unpack(b, (form,), 'u1'))
    np.testing.assert_allclose(measured[0], a+m+d, atol=1e-10, rtol=0.)
    np.testing.assert_allclose(reference[0], m+d, atol=1e-10, rtol=0.)
    return dict(masks=mask, measured=flags(measured, mask), reference=flags(reference, mask),
                report=flags(d[None], mask[:1]))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.terms) as terms, read(a.source) as anchors:
        prior = inherit(db, terms, 'projection_terms_v1',
                        dict(arms=ARMS, clocks=CLOCKS, cut=CUT, fields=FIELDS, bits=RULES,
                             missing=MISSING, dtype='u1', shape=[len(ARMS), DRAWS, 3],
                             report_shape=[1, DRAWS, 3], numpy=np.__version__), SOURCES)
        if (prior['settings']['cut'] != CUT or prior['settings']['terms'] != ['anchor', 'motion', 'report']
                or prior['parent']['settings']['arms'] != [list(k) for k in ARMS]):
            raise ValueError('unexpected parent analysis')
        for profile in ('guarded', 'bundled'):
            views = terms.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in CLOCKS:
                records = []
                for i, *rest in views:
                    stop()
                    if anchors.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone() != (i, *rest[:-1]):
                        raise ValueError('view mismatch')
                    r = replay(anchors, terms, i, name)
                    db.execute('INSERT INTO warnings VALUES (?,?,?,?,?,?)',
                               (i, name, *(pack(r[key], 'u1') for key in FIELDS)))
                    records.append(r)
                rows.extend(summarize(profile, name, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 264 or db.execute('SELECT count(*) FROM warnings').fetchone()[0] != 440:
            raise ValueError('incomplete axis comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_axes_v1', ('source', 'terms'),
            ('projection_axes', 'projection_axes_study', *SOURCES[1:]), run)
