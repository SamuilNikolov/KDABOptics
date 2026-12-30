"""Reweight existing control outcomes while retaining all original calibration decisions."""
import numpy as np

from .distinct_study import read
from .projection_common_transfer import RULES, SHAPE
from .projection_common_weight import FIELDS, samples, summarize
from .projection_repeats import NAMES
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT,withheld INTEGER);
CREATE TABLE sensitivity(clock TEXT,rule TEXT,data BLOB,PRIMARY KEY(clock,rule)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.transfer) as parent, read(a.distance) as distance:
        prior = inherit(db, parent, 'projection_common_transfer_v1',
                        dict(fields=FIELDS, shape=[11, len(FIELDS), 65], dtype='<f8',
                             order=['full', 'without_recording', 'omit_passages_in_ascending_order'],
                             numpy=np.__version__),
                        ('projection_common_transfer', 'projection_common_transfer_study',
                         'projection_repeats', 'turn_study'))
        ref = meta(distance)
        if (ref['study'] != 'projection_display_uncertainty_v1'
                or ref['hashes']['source'] != prior['hashes']['projection']
                or ref['hashes']['clock'] != prior['hashes']['source']
                or prior['settings']['rules'] != list(RULES) or SHAPE != (3, 65, 96, 3)):
            raise ValueError('incompatible original controls')
        views = parent.execute('SELECT * FROM views ORDER BY id').fetchall()
        groups = np.array([r[1] for r in views])
        flagged = []
        for i, *rest in views:
            v, = distance.execute("SELECT data FROM controls WHERE id=? AND clock='shared'", (i,)).fetchone()
            x = unpack(v, (96, 3, 3, 3), '<f8')[..., 0, 0]
            flagged.append(int((abs(x) >= 25.).sum()))
            db.execute('INSERT INTO views VALUES (?,?,?,?,?,?)', (i, *rest, int(flagged[-1] > 0)))
        exclude = np.array(flagged) > 0
        if sum(flagged) != 188 or exclude.sum() != 1 or len(np.unique(groups[~exclude])) != 9:
            raise ValueError('unmatched sensitivity sample')
        for clock in NAMES:
            counts = []
            for i, *_ in views:
                stop()
                c, raw = parent.execute('SELECT code,counts FROM results WHERE id=? AND clock=?',
                                        (i, clock)).fetchone()
                code = unpack(c, (len(RULES), *SHAPE), 'u1')[:, 0]
                x = np.stack([(code > 0).sum((-1, -2)), (code == 2).sum((-1, -2))], -1)
                np.testing.assert_array_equal(x, unpack(raw, (3, 3, 65, 6), '<i2')[:, 0, :, :2])
                counts.append(x)
            for rule, panel in zip(RULES, np.stack(counts, 1), strict=True):
                values = samples(panel, groups, exclude)
                db.execute('INSERT INTO sensitivity VALUES (?,?,?)', (clock, rule, pack(values, '<f8')))
                rows.extend(summarize(clock, rule, values))
            db.commit()
    if len(rows) != 252:
        raise ValueError('incomplete summaries')


if __name__ == '__main__':
    execute(__doc__, 'projection_common_weight_v1', ('transfer', 'distance'),
            ('projection_common_weight', 'projection_common_weight_study', 'projection_common_transfer',
             'projection_common_transfer_study', 'projection_repeats', 'turn_study'), run)
