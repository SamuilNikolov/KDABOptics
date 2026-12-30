"""Replay a tied camera selection once more, with no backdated optical measurements."""
from collections import Counter
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, GRID
from .projection_anchors import images
from .projection_sky import PROFILES, SKIES
from .projection_wait import (ARMS, LOCK, MIN_COUNT, SHAPE, WAIT, extend, observations,
                              proximity, score, summarize)
from .report_projection_study import CASES, CUT, packets
from .reserve_protocol import identifier
from .single_schedule import checkpoint
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,initial TEXT,start INTEGER,track INTEGER,status TEXT,top INTEGER,second INTEGER,
 slots BLOB,reason BLOB,mask BLOB,delta BLOB,codes BLOB,proximity BLOB);
CREATE TABLE observations(id INTEGER REFERENCES views,slot INTEGER,ax REAL,ay REAL,width REAL,
 PRIMARY KEY(id,slot)) WITHOUT ROWID;
"""


def traces(single, vec, folder, archive, proof, i, sig, profile, trace, available):
    key, label, old, filename, n, exact, length = single.execute("""SELECT signature,profile,trace,
        checkpoint,common,exact,right_n FROM views WHERE id=?""", (i,)).fetchone()
    if (key, label, old, n) != (sig, profile, trace, exact):
        raise ValueError('incompatible optical provenance')
    cohort, = vec.execute("SELECT cohort FROM takes WHERE id=? AND rig='fixed'", (i,)).fetchone()
    header = dict(version=archive, cohort=cohort, source=sig, profile=profile, trace=trace, right_frames=length)
    name, payload = checkpoint(folder, proof, header)
    common = payload['common']
    if (name != filename or n != len(common) or payload['stats']['exact'] != n
            or [x[0] for x in common] != np.flatnonzero(unpack(available, (480,), 'u1')).tolist()):
        raise ValueError('different replay schedule')
    return dict(common)


def reference(src, i, lens, reports, lock, frames, age, retained):
    points = observations(frames, lock, LOCK)
    expected = {s: (x, y, w) for s, x, y, w in src.execute(
        'SELECT slot,ax,ay,width FROM observations WHERE id=?', (i,))}
    if expected != points:
        raise ValueError('original anchors differ')
    result = score(lens, reports, lock, LOCK, points, age, retained)
    s, r = src.execute("SELECT slots,reason FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
    np.testing.assert_array_equal(result[0], unpack(s, SHAPE, '<i2'))
    np.testing.assert_array_equal(result[1], unpack(r, SHAPE, 'u1'))
    for j, (axis, m) in enumerate(ARMS):
        v, b = src.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock='shared'
            AND axis=? AND shift=?""", (i, axis, m)).fetchone()
        np.testing.assert_array_equal(result[2][j], unpack(v, (DRAWS, 3, 2), '<f8'))
        np.testing.assert_array_equal(result[3], unpack(b, (DRAWS, 3), 'u1'))
    return points, result


def visit(db, src, vec, radio, acq, entry, frames):
    i, passage, config, profile, sig, seed, sky, camera, track, status, top, second, *_ = entry
    first, final, start = extend(frames)
    if (first.track, first.status, first.count, first.second) != (track, status, top, second):
        raise ValueError('different initial selection')
    lens = lens_from_record(json.loads(camera), 0, True)
    age, retained, all_reports = packets(radio, passage, 'shared')
    reports = all_reports[[CASES.index(arm) for arm in ARMS]]
    points, baseline = reference(src, i, lens, reports, first, frames, age, retained)
    recovered = first.track is None and final.track is not None
    if start == LOCK:
        result = baseline
    else:
        points = observations(frames, final, start)
        result = score(lens, reports, final, start, points, age, retained)
    slots, reasons, delta, mask, codes = result
    if not recovered:
        np.testing.assert_array_equal(baseline[-1], codes)
    original, = acq.execute('SELECT codes FROM views WHERE id=?', (i,)).fetchone()
    prior = unpack(original, (5, len(ARMS), DRAWS, 3), 'u1')
    np.testing.assert_array_equal(prior[-1], baseline[-1])
    # Reference position and width diagnostic enter after both scores are final.
    traj = np.asarray(vec.execute(
        'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall())
    np.testing.assert_allclose(traj[:, 0], GRID, rtol=0., atol=1e-7)
    tag = images(lens, slots, reasons, points, traj[:, 1:])[2]
    flagged, n, far, unique, distant = proximity(mask, slots, tag)
    counts = dict(recordings=1, initial_tracks=int(track is not None), ties=int(start == WAIT),
                  recovered=int(recovered), selected=int(final.track is not None),
                  extra_points=len(points) if recovered else 0, extra_pairs=n if recovered else 0,
                  far_pairs=far if recovered else 0, extra_distinct=unique if recovered else 0,
                  far_distinct=distant if recovered else 0)
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (*entry[:7], status, start, final.track, final.status, final.count, final.second,
                pack(slots, '<i2'), pack(reasons, 'u1'), pack(mask, 'u1'), pack(delta, '<f8'),
                pack(codes, 'u1'), pack(tag, 'u1')))
    db.executemany('INSERT INTO observations VALUES (?,?,?,?,?)',
                   ((i, s, *point) for s, point in points.items()))
    return baseline[-1], codes, prior[0], flagged & recovered, passage, seed, counts


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.schedule) as single, read(a.vectors) as vec,
          read(a.clock) as radio, read(a.acquisition) as acq):
        prior = inherit(db, acq, 'projection_acquisition_v1',
                        dict(arms=ARMS, clock='shared', cut=CUT, frames=[LOCK, WAIT],
                             minima=[MIN_COUNT, 2*MIN_COUNT], code_shape=[len(ARMS), DRAWS, 3],
                             codes=['unavailable', 'quiet', 'warning'], proximity=['missing', 'near', 'far'],
                             numpy=np.__version__),
                        ('source', 'clock', 'vectors', 'projection_acquisition', 'projection_anchors',
                         'projection_sky', 'projection_terms', 'report_projection', 'report_projection_study',
                         'turn_study', 'pixel_clock'))
        original = meta(single)
        hashes = meta(db)['hashes']
        if (original['study'] != 'single_schedule_v1' or prior['settings']['arms'] != list(map(list, ARMS))
                or original['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')
                or any(original['hashes'][k] != hashes[k] for k in (
                    'source', 'clock', 'archive', 'single_schedule', 'single_replay'))):
            raise ValueError('different input measurements')
        folder = a.archive.parent
        completion = json.loads(a.archive.read_bytes())
        proof = dict(completion['files'])
        if len(proof) != 110 or digest(folder/'manifest.json') != completion['manifest']:
            raise ValueError('unverified archive')
        stamp = identifier(json.loads((folder/'manifest.json').read_bytes()))
        for profile in PROFILES:
            data = []
            for entry in src.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,track,
                    status,top,second,trace,available FROM views WHERE profile=? ORDER BY id""", (profile,)):
                stop()
                frames = traces(single, vec, folder, stamp, proof, entry[0], entry[4], profile, *entry[-2:])
                data.append((entry[6], visit(db, src, vec, radio, acq, entry, frames)))
            for sky in ('all', *SKIES):
                stop()
                sample = [x for setting, x in data if sky == 'all' or setting == sky]
                arrays = [np.asarray(x) for x in zip(*(v[:-1] for v in sample), strict=True)]
                if (len(sample) != (55 if sky == 'all' else 11)
                        or len(set(arrays[4])) != 9 or len(set(arrays[5])) != 5):
                    raise ValueError('incomplete sample')
                counts = Counter()
                for v in sample:
                    counts.update(v[-1])
                rows.extend(summarize(profile, sky, *arrays, counts))
            db.commit()
        if proof or len(rows) != 60:
            raise ValueError('unmatched traces or missing summaries')


if __name__ == '__main__':
    execute(__doc__, 'projection_wait_v1', ('source', 'schedule', 'vectors', 'clock', 'acquisition', 'archive'),
            ('projection_wait', 'projection_wait_study', 'projection_anchors', 'projection_terms',
             'projection_sky', 'projection_encounter', 'projection_acquisition', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study', 'single_schedule', 'single_replay',
             'reserve_protocol'), run)
