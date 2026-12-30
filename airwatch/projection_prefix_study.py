"""Audit appearance ties, shared frames and the spatial separation of optical candidates."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import GRID
from .projection_prefix import ARMS, FIRST, LOCK, MIN_NEAR, WAIT, diagnose, inspect, summarize
from .projection_sky import PROFILES
from .projection_wait_study import traces
from .report_projection import FPS
from .reserve_protocol import identifier
from .trial_archive import execute, inherit, meta
from .turn_study import unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,status TEXT,category TEXT,initial TEXT,later TEXT);
CREATE TABLE frames(id INTEGER REFERENCES views,slot INTEGER,present INTEGER,leaders INTEGER,
 max_px REAL,max_widths REAL,min_iou REAL,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE candidates(id INTEGER,slot INTEGER,track INTEGER,cx REAL,cy REAL,width REAL,height REAL,
 ax REAL,ay REAL,error_px REAL,near INTEGER,PRIMARY KEY(id,slot,track),
 FOREIGN KEY(id,slot) REFERENCES frames) WITHOUT ROWID;
"""


def visit(db, vec, wait, acq, entry, frames):
    i, passage, config, profile, sig, seed, sky, camera, track, status, *_ = entry
    info = inspect(frames)
    first, later, positions, geometry = info
    if (status == 'used' and first != {track} or (status == 'ambiguous') != (len(first) > 1)
            or status in ('short', 'empty') and first):
        raise ValueError('different appearance counts')
    ready, chosen, after = wait.execute('SELECT start,track,status FROM views WHERE id=?', (i,)).fetchone()
    if (ready != (WAIT if len(first) > 1 else LOCK)
            or ready == WAIT and ((len(later) > 1) != (after == 'ambiguous')
                                   or (len(later) == 1 and later != {chosen}))):
        raise ValueError('different extended choice')
    lens = lens_from_record(json.loads(camera), 0, True)
    trajectory = np.asarray(vec.execute(
        'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall())
    np.testing.assert_allclose(trajectory[:, 0], GRID, rtol=0., atol=1e-7)
    t = np.arange(FIRST, LOCK)/FPS
    if t.min() < GRID[0] or t.max() > GRID[-1]:
        raise ValueError('time outside simulator reference')
    xy, inside = lens.project(np.stack([np.interp(t, GRID, v) for v in trajectory[:, 1:].T], axis=-1))
    if not inside.all():
        raise ValueError('reference outside view')
    label, stats, tags = diagnose(*info, xy)
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               (*entry[:7], status, label, json.dumps(sorted(first)), json.dumps(sorted(later))))
    db.executemany('INSERT INTO frames VALUES (?,?,?,?,?,?,?)', ((i, *r) for r in geometry))
    db.executemany('INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   ((i, *key, *row, *tags.get(key, (None, None))) for key, row in positions.items()))
    raw, = acq.execute('SELECT codes FROM views WHERE id=? AND signature=?', (i, sig)).fetchone()
    planned = unpack(raw, (5, len(ARMS), 96, 3), 'u1')[0]
    return passage, seed, label, stats, planned, geometry


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.schedule) as single, read(a.vectors) as vec,
          read(a.wait) as wait, read(a.acquisition) as acq):
        prior = inherit(db, wait, 'projection_wait_v1',
                        dict(arms=ARMS, fps=FPS, first=FIRST, lock=LOCK, extended=WAIT,
                             min_near=MIN_NEAR, numpy=np.__version__),
                        ('source', 'schedule', 'vectors', 'acquisition', 'archive', 'projection_wait',
                         'projection_wait_study', 'projection_terms', 'projection_sky', 'turn_study',
                         'pixel_clock', 'report_projection', 'single_schedule', 'single_replay',
                         'reserve_protocol'))
        if (prior['settings']['arms'] != list(map(list, ARMS)) or
                meta(single)['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('changed settings or optics')
        folder = a.archive.parent
        completion = json.loads(a.archive.read_bytes())
        proof = dict(completion['files'])
        if len(proof) != 110 or digest(folder/'manifest.json') != completion['manifest']:
            raise ValueError('unverified archive')
        stamp = identifier(json.loads((folder/'manifest.json').read_bytes()))
        for profile in PROFILES:
            data = []
            for entry in src.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,track,
                    status,trace,available FROM views WHERE profile=? ORDER BY id""", (profile,)):
                stop()
                frames = traces(single, vec, folder, stamp, proof, entry[0], entry[4], profile, *entry[-2:])
                data.append(visit(db, vec, wait, acq, entry, frames))
            if len(data) != 55:
                raise ValueError('incomplete panel')
            rows.extend(summarize(profile, data))
            db.commit()
        if proof or len(rows) != 54:
            raise ValueError('unmatched traces or missing summaries')


if __name__ == '__main__':
    execute(__doc__, 'projection_prefix_v1', ('wait', 'source', 'schedule', 'vectors', 'acquisition', 'archive'),
            ('projection_prefix', 'projection_prefix_study', 'projection_wait', 'projection_wait_study',
             'projection_sky', 'projection_anchors', 'projection_terms', 'report_projection', 'pixel_clock',
             'turn_study', 'single_schedule', 'single_replay', 'reserve_protocol'), run)
