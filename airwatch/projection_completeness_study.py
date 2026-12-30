"""Trace incomplete encounter warnings to support stages and image-point choices."""
import numpy as np

from .distinct_study import read
from .projection_completeness import summarize
from .projection_encounter import code_blocks
from .projection_support import REASONS, USABLE
from .report_projection import CLOCKS, CUT
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE controls(id INTEGER REFERENCES views,clock TEXT,mask BLOB,reason BLOB,measured BLOB,
 reference BLOB,flagged BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, original, anchors, support, i, name):
    key = i, name
    bind = " WHERE id=? AND clock=? AND axis='control' AND shift=0"
    m, code = original.execute("SELECT mask,code FROM blocks"+bind, key).fetchone()
    mask, flagged, x, y = anchors.execute(
        "SELECT mask,concern,measured,reference FROM decisions"+bind, key).fetchone()
    stage, warning = support.execute("SELECT windows,warnings FROM checks"+bind, key).fetchone()
    shape = (96, 3)
    pairs, old, reason, calls, checks, flag = (unpack(z, shape, 'u1')
                                              for z in (m, code, stage, warning, mask, flagged))
    measured, reference = (code_blocks(pairs, unpack(z, (*shape, 2), '<f8')) for z in (x, y))
    if (not np.array_equal(old, measured) or not np.array_equal(checks, pairs)
            or not np.array_equal(measured == 2, calls)
            or not np.array_equal(measured != 0, reason == USABLE)):
        raise ValueError('archives disagree on block evidence')
    db.execute('INSERT INTO controls VALUES (?,?,?,?,?,?,?)',
               (i, name, m, stage, code, pack(reference, 'u1'), flagged))
    return reason, measured, reference, flag


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.encounters) as original, read(a.anchors) as anchors, read(a.support) as support:
        parent = inherit(db, original, 'projection_encounter_v1',
                         dict(cut=CUT, shape=[96, 3], dtype='u1', stages=REASONS, numpy=np.__version__,
                              codes=['unavailable', 'quiet', 'warning'], clocks=CLOCKS),
                         ('projection_encounter', 'report_projection', 'projection_anchors', 'turn_study'))
        am, sm = meta(anchors), meta(support)
        own = meta(db)['hashes']
        if (am['study'] != 'projection_anchors_v1' or sm['study'] != 'projection_support_v1'
                or am['hashes']['source'] != parent['hashes']['source']
                or sm['hashes']['projection'] != parent['hashes']['source']
                or am['parent'] != parent['parent'] or sm['parent'] != parent['parent']
                or am['hashes']['projection_anchors'] != own['projection_anchors']
                or sm['hashes']['projection_support'] != own['projection_support']
                or sm['settings']['codes'] != list(REASONS)
                or any(x['settings']['cut'] != CUT for x in (parent, am, sm))):
            raise ValueError('different replay origins or scoring rules')
        for profile in ('guarded', 'bundled'):
            views = original.execute("""SELECT id,passage,config,profile,signature,seed FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in CLOCKS:
                stop()
                cells = [visit(db, original, anchors, support, i, name) for i, *_ in views]
                rows.extend(summarize(profile, name, groups, seeds, *map(np.stack, zip(*cells, strict=True))))
                db.commit()
        if len(rows) != 184 or db.execute('SELECT count(*) FROM controls').fetchone()[0] != 440:
            raise ValueError('incomplete study')


if __name__ == '__main__':
    execute(__doc__, 'projection_completeness_v1', ('encounters', 'anchors', 'support'),
            ('projection_completeness', 'projection_completeness_study', 'projection_support',
             'projection_encounter', 'projection_anchors', 'projection_terms', 'report_projection',
             'turn_study'), run)
