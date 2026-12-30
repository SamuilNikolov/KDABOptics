"""Transfer norm cutoffs from original shared timing to new reports and omitted passages."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_common_transfer import FIELDS, RULES, SHAPE, decisions, summarize
from .projection_repeats import ARMS, NAMES, REPEATS, schedules
from .projection_repeats_study import generate
from .report_projection import CUT, Lock, evaluate, match
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,common REAL,held REAL,code BLOB,counts BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def boundaries(check, original):
    views = original.execute("SELECT id,passage FROM views WHERE profile='guarded' ORDER BY signature").fetchall()
    result = {}
    for omitted, recording, edge in check.execute("""SELECT omitted,recordings,boundary FROM samples
                                    WHERE profile='guarded' AND clock='shared'"""):
        if json.loads(recording) != [i for i, g in views if g != omitted]:
            raise ValueError('calibration recording mismatch')
        result[omitted] = edge
    if set(result) != set(range(10)):
        raise ValueError('incomplete calibration')
    return result


def visit(db, parent, original, row, name, reports, correction, kept, edges):
    i, passage, _, _, _, camera, *state = row
    lens = lens_from_record(json.loads(camera), 0, True)
    data = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    slots = np.array([s for s, _, _ in data], int)
    points = np.array([(x, y) for _, x, y in data], float).reshape(-1, 2)
    choice, reason = match(Lock(*state), slots, correction, kept)
    active = choice >= 0
    selected = np.full(choice.shape, -1, int)
    xy = np.full((*active.shape, 2), np.nan)
    selected[active] = slots[choice[active]]
    xy[active] = points[choice[active]]
    raw = parent.execute('SELECT slots,reason,mask,code FROM outcomes WHERE id=? AND clock=?', (i, name)).fetchone()
    delta, mask = evaluate(lens, reports, xy, reason)[:2]
    code, counts = decisions(delta.reshape(*SHAPE, 2), mask.reshape(SHAPE), edges[0], edges[passage])
    for x, blob, dtype in zip((selected, reason, mask, code[0]), raw, ('<i2', 'u1', 'u1', 'u1'), strict=True):
        np.testing.assert_array_equal(x, unpack(blob, x.shape, dtype))
    db.execute('INSERT INTO results VALUES (?,?,?,?,?,?)',
               (i, name, edges[0], edges[passage], pack(code, 'u1'), pack(counts, '<i2')))
    return counts


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.repeats) as parent, read(a.check) as check, read(a.projection) as original,
          read(a.source) as radio, read(a.vectors) as vectors):
        prev = inherit(db, parent, 'projection_repeats_v1',
                       dict(shape=[len(RULES), *SHAPE], fields=FIELDS, rules=RULES, arms=ARMS, cut=CUT,
                            repeats=REPEATS, clocks=NAMES, numpy=np.__version__, dtype='u1'),
                       ('projection', 'source', 'vectors', 'pixel_clock', 'projection_repeats',
                        'projection_repeats_study', 'report_projection', 'turn_study'))
        comp = meta(check)
        own = meta(db)['hashes']
        if (comp['study'] != 'projection_common_threshold_v1' or prev['settings']['cut'] != CUT
                or ARMS != (('control', 0), ('along', 25), ('right', 25)) or NAMES != ('shared', 'late100')
                or comp['hashes']['source'] != own['projection']
                or any(own[k] != comp['hashes'][k] for k in ('projection_common_threshold',
                        'projection_common_threshold_study', 'report_projection', 'turn_study'))
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible inputs')
        edges = boundaries(check, original)
        records = {name: [] for name in NAMES}
        groups = []
        for passage in range(1, 10):
            stop()
            views = original.execute("""SELECT id,passage,config,seed,sky,camera,track,status,top,second FROM views
                                     WHERE passage=? AND profile='guarded' ORDER BY id""", (passage,)).fetchall()
            seeds, signals = schedules(passage)
            if ([(j, s) for j, s in enumerate(seeds)] != parent.execute(
                    'SELECT replicate,seed FROM seeds WHERE passage=? ORDER BY replicate', (passage,)).fetchall()
                    or [v[:5] for v in views] != parent.execute(
                    'SELECT * FROM views WHERE passage=? ORDER BY id', (passage,)).fetchall()):
                raise ValueError('inconsistent schedules')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', (v[:5] for v in views))
            groups.extend([passage]*len(views))
            for name in NAMES:
                reports, age = generate(radio, vectors, passage, {x[2] for x in views}, signals, name)
                for row in views:
                    stop()
                    records[name].append(visit(db, parent, original, row, name, reports, age,
                                               signals.retained, edges))
                db.commit()
            print('Checked passage', passage, flush=True)
        rows.extend(summarize(np.array([records[name] for name in NAMES]), np.array(groups)))


if __name__ == '__main__':
    execute(__doc__, 'projection_common_transfer_v1', ('repeats', 'check', 'projection', 'source', 'vectors'),
            ('projection_common_transfer', 'projection_common_transfer_study', 'projection_common_threshold',
             'projection_common_threshold_study', 'projection_repeats',
             'projection_repeats_study', 'report_projection', 'pixel_clock', 'turn_study'), run)
