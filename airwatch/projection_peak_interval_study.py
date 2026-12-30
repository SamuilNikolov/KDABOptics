"""Apply archived encounter boundaries to every exposure choice on the original reports."""
import json

import numpy as np

from .distinct_study import read
from .projection_peak import RULES as FITS, SHAPE, peak
from .projection_peak_interval import ARMS, BANDS, CUT, FIELDS, RATE, RULES, WIDE, collect, decisions, summarize
from .projection_repeats import ARMS as CHECK, NAMES
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,limits BLOB,code BLOB,outcomes BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, interval, fitted, i, name, limits):
    key = i, name
    raw, m, c = interval.execute('SELECT delta,mask,codes FROM comparisons WHERE id=? AND clock=?',
                                 key).fetchone()
    shape = (len(WIDE), len(ARMS), 96, 3)
    score = np.linalg.norm(unpack(raw, (*shape, 2), '<f8'), axis=-1)
    mask = unpack(m, shape, 'u1')
    code = decisions(score, mask, limits)
    np.testing.assert_array_equal(code[0], unpack(c, shape, 'u1'))
    a, b = fitted.execute('SELECT maximum,code FROM results WHERE id=? AND clock=?', key).fetchone()
    subset = [ARMS.index(x) for x in CHECK]
    zero = WIDE.index(0)
    np.testing.assert_array_equal(peak(score[zero, subset]), unpack(a, SHAPE[:-1], '<f8')[:, 0])
    old = unpack(b, (len(FITS), *SHAPE), 'u1')
    for j, rule in enumerate(RULES[1:], 1):
        np.testing.assert_array_equal(code[j, zero, subset], old[FITS.index(rule), :, 0])
    result = collect(code, mask)
    db.execute('INSERT INTO results VALUES (?,?,?,?,?)',
               (*key, pack(limits, '<f8'), pack(code, 'u1'), pack(result, 'u1')))
    return result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.interval) as original, read(a.peak) as fitted:
        settings = dict(arms=ARMS, offsets=WIDE, ticks_per_s=RATE, bands=BANDS, rules=RULES,
                        fields=FIELDS, names=NAMES, fixed=CUT, numpy=np.__version__,
                        shape=[len(BANDS), len(RULES), len(ARMS), 96, len(FIELDS)], dtype='u1')
        base = inherit(db, original, 'projection_interval_v1', settings,
                       ('projection_interval', 'projection_interval_study', 'projection_terms',
                        'projection_anchors', 'projection_retiming', 'report_projection', 'turn_study'))
        other, own = meta(fitted), meta(db)
        if (other['study'] != 'projection_peak_v1' or other['hashes']['projection'] != base['hashes']['original']
                or any(own['hashes'][k] != other['hashes'][k] for k in
                       ('projection_peak', 'projection_peak_study', 'projection_repeats', 'turn_study'))
                or base['settings']['arms'] != list(map(list, ARMS)) or base['settings']['offsets'] != list(WIDE)
                or base['settings']['cut'] != CUT or base['settings']['ticks_per_s'] != RATE
                or other['settings']['rules'] != list(FITS) or other['settings']['arms'] != list(map(list, CHECK))
                or other['settings']['clocks'] != list(NAMES) or SHAPE != (3, 65, 96, 3)):
            raise ValueError('incompatible archives')
        views = original.execute("""SELECT id,passage,config,seed,sky FROM views
                                 WHERE profile='guarded' ORDER BY id""").fetchall()
        groups = np.array([v[1] for v in views])
        seeds = np.array([v[3] for v in views])
        if (views != fitted.execute('SELECT * FROM views ORDER BY id').fetchall()
                or len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5):
            raise ValueError('recording mismatch')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
        limits = {}
        for rule, g, recordings, info in fitted.execute('SELECT * FROM fits'):
            if json.loads(recordings) != [i for i, passage, *_ in views if passage != g]:
                raise ValueError('calibration recording mismatch')
            limits[rule, g] = json.loads(info)['boundary']
        for name in NAMES:
            records = []
            for i, passage, *_ in views:
                stop()
                edges = np.array([limits[r, passage if r == 'other_passages' else 0] for r in RULES[1:]])
                records.append(visit(db, original, fitted, i, name, edges))
            rows.extend(summarize(name, np.stack(records), groups, seeds))
            db.commit()
        if len(rows) != 80:
            raise ValueError('incomplete timing comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_peak_interval_v1', ('interval', 'peak'),
            ('projection_peak_interval', 'projection_peak_interval_study', 'projection_interval',
             'projection_interval_study', 'projection_terms', 'projection_anchors', 'projection_retiming',
             'projection_peak', 'projection_peak_study', 'projection_repeats', 'report_projection',
             'pixel_clock', 'turn_study'), run)
