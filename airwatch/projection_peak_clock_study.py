"""Count frozen decisions under panel, passage, recording and replay time shifts."""
import numpy as np

from .distinct_study import read
from .projection_peak_clock import SCOPES, compare
from .projection_peak_interval import ARMS, BANDS, FIELDS, RATE, RULES, WIDE
from .projection_repeats import NAMES
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE curves(clock TEXT,band INTEGER,rule TEXT,axis TEXT,shift INTEGER,scope TEXT,
 groups INTEGER,counts BLOB,PRIMARY KEY(clock,band,rule,axis,shift,scope)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    code_shape = (len(RULES), len(WIDE), len(ARMS), 96, 3)
    flag_shape = (len(BANDS), len(RULES), len(ARMS), 96, len(FIELDS))
    with read(a.interval) as source:
        parent = inherit(db, source, 'projection_peak_interval_v1',
                         dict(scopes=SCOPES, bands=BANDS, ticks_per_s=RATE, dtype='<i4',
                              columns='eligible then ordered warning counts by tick',
                              order='sorted passage, increasing recording id and draw', numpy=np.__version__),
                         ('projection_peak_interval', 'projection_peak_interval_study', 'projection_interval',
                          'projection_retiming', 'projection_anchors', 'projection_repeats', 'turn_study'))
        settings = parent['settings']
        if (settings['shape'] != list(flag_shape) or settings['fields'] != list(FIELDS)
                or settings['offsets'] != list(WIDE) or settings['ticks_per_s'] != RATE
                or settings['arms'] != list(map(list, ARMS)) or settings['bands'] != list(map(list, BANDS))
                or settings['rules'] != list(RULES) or settings['names'] != list(NAMES)
                or settings['dtype'] != 'u1'):
            raise ValueError('incompatible interval archive')
        views = source.execute('SELECT * FROM views ORDER BY id').fetchall()
        groups = np.array([x[1] for x in views])
        if len(views) != 55 or len(set(groups)) != 9:
            raise ValueError('incomplete panel')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
        for clock in NAMES:
            stop()
            code = np.empty((len(views), *code_shape), dtype='u1')
            flags = np.empty((len(views), *flag_shape), dtype='u1')
            for i, (key, *_) in enumerate(views):
                c, f = source.execute('SELECT code,outcomes FROM results WHERE id=? AND clock=?',
                                      (key, clock)).fetchone()
                code[i] = unpack(c, code_shape, 'u1')
                flags[i] = unpack(f, flag_shape, 'u1')
            for b, band in enumerate(BANDS):
                take = [WIDE.index(x) for x in band]
                for r, rule in enumerate(RULES):
                    stop()
                    for j, (axis, m) in enumerate(ARMS):
                        window = code[:, r, :, j].take(take, axis=1).swapaxes(1, 2)
                        result, curves = compare(window, flags[:, b, r, j], groups, band.index(0), j == 0)
                        for scope, row in result.items():
                            db.execute('INSERT INTO curves VALUES (?,?,?,?,?,?,?,?)',
                                       (clock, b, rule, axis, m, scope, row['groups'], pack(curves[scope], '<i4')))
                            rows.append(dict(clock=clock, rule=rule, axis=axis, shift_m=m,
                                             start_ms=round(1000*band[0]/RATE), end_ms=round(1000*band[-1]/RATE),
                                             offsets=len(band), scope=scope, scheduled=len(views)*96, **row))
            db.commit()
        if len(rows) != 320:
            raise ValueError('missing comparisons')


if __name__ == '__main__':
    execute(__doc__, 'projection_peak_clock_v1', ('interval',),
            ('projection_peak_clock', 'projection_peak_clock_study', 'projection_peak_interval',
             'projection_peak_interval_study', 'projection_interval', 'projection_retiming',
             'projection_anchors', 'projection_repeats', 'turn_study'), run)
