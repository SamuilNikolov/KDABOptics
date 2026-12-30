"""Evaluate image motion on the original prefix before comparing with the reports."""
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
from .projection_wait import (ARMS, LOCK, MIN_COUNT, observations,
                              proximity, score, summarize)
from .report_projection_study import CASES, CUT, packets
from .reserve_protocol import identifier
from .projection_tie_motion import MARGIN, RULES, ENDPOINT, resolve
from .projection_wait_study import reference, traces
from .projection_prefix import MIN_NEAR
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER,rule TEXT,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,initial TEXT,start INTEGER,track INTEGER,status TEXT,top INTEGER,second INTEGER,
 slots BLOB,reason BLOB,mask BLOB,delta BLOB,codes BLOB,proximity BLOB,prefix_near INTEGER,first_slots TEXT,scores TEXT,
 PRIMARY KEY(id,rule));
CREATE TABLE observations(id INTEGER,rule TEXT,slot INTEGER,ax REAL,ay REAL,width REAL,
 PRIMARY KEY(id,rule,slot),FOREIGN KEY(id,rule) REFERENCES views) WITHOUT ROWID;
"""


def visit(db, src, vec, radio, acq, prefix, entry, frames):
    i, passage, config, profile, sig, seed, sky, camera, track, status, top, second, *_ = entry
    lens = lens_from_record(json.loads(camera), 0, True)
    choices = resolve(frames, lens.f)
    first = choices.original
    if (first.track, first.status, first.count, first.second) != (track, status, top, second):
        raise ValueError('different initial selection')
    age, retained, all_reports = packets(radio, passage, 'shared')
    reports = all_reports[[CASES.index(arm) for arm in ARMS]]
    original_points, baseline = reference(src, i, lens, reports, first, frames, age, retained)
    original, = acq.execute('SELECT codes FROM views WHERE id=?', (i,)).fetchone()
    prior = unpack(original, (5, len(ARMS), DRAWS, 3), 'u1')
    np.testing.assert_array_equal(prior[-1], baseline[-1])
    traj = np.asarray(vec.execute(
        'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall())
    np.testing.assert_allclose(traj[:, 0], GRID, rtol=0., atol=1e-7)
    for rule in RULES:
        final = getattr(choices, rule)
        start = LOCK
        recovered = first.track is None and final.track is not None
        if not recovered:
            points, result = original_points, baseline
        else:
            points = observations(frames, final, start)
            result = score(lens, reports, final, start, points, age, retained)
        slots, reasons, delta, mask, codes = result
        # Prefix proximity and trajectory do not enter either selection.
        tag = images(lens, slots, reasons, points, traj[:, 1:])[2]
        flagged, n, far, unique, distant = proximity(mask, slots, tag)
        counts = dict(recordings=1, initial_tracks=int(track is not None), ties=int(status == 'ambiguous'),
                      recovered=int(recovered), selected=int(final.track is not None),
                      extra_points=len(points) if recovered else 0, extra_pairs=n if recovered else 0,
                      far_pairs=far if recovered else 0, extra_distinct=unique if recovered else 0,
                      far_distinct=distant if recovered else 0)
        close = None
        if recovered:
            hits, seen = prefix.execute("""SELECT sum(near),count(near) FROM candidates
                WHERE id=? AND track=?""", (i, final.track)).fetchone()
            if seen:
                close = int(hits >= MIN_NEAR)
        counts.update(prefix_absent=int(recovered and close is None), prefix_near=int(close == 1),
                      prefix_far=int(close == 0), near_then_far=int(close == 1 and distant > 0),
                      near_then_missing=int(close == 1 and unique == 0),
                      far_then_far=int(close == 0 and distant > 0),
                      far_then_missing=int(close == 0 and unique == 0))
        db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (i, rule, *entry[1:7], status, start, final.track, final.status, final.count, final.second,
                    pack(slots, '<i2'), pack(reasons, 'u1'), pack(mask, 'u1'), pack(delta, '<f8'),
                    pack(codes, 'u1'), pack(tag, 'u1'), close, json.dumps(choices.shared), json.dumps(choices.scores)))
        db.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?)',
                       ((i, rule, s, *point) for s, point in points.items()))
        yield rule, (baseline[-1], codes, prior[0], flagged & recovered, passage, seed, counts)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.schedule) as single, read(a.vectors) as vec,
          read(a.clock) as radio, read(a.acquisition) as acq, read(a.prefix) as prefix):
        prior = inherit(db, prefix, 'projection_prefix_v1',
                        dict(arms=ARMS, clock='shared', cut=CUT, frames=LOCK, rules=RULES, margin=MARGIN, endpoint=ENDPOINT,
                             minimum=MIN_COUNT, code_shape=[len(ARMS), DRAWS, 3],
                             codes=['unavailable', 'quiet', 'warning'], proximity=['missing', 'near', 'far'],
                             numpy=np.__version__),
                        ('source', 'vectors', 'acquisition', 'archive', 'schedule', 'projection_prefix',
                         'projection_prefix_study', 'projection_wait', 'projection_wait_study', 'projection_anchors',
                         'projection_sky', 'projection_terms', 'report_projection', 'turn_study', 'pixel_clock'))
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
            records = {rule: [] for rule in RULES}
            for entry in src.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,track,
                    status,top,second,trace,available FROM views WHERE profile=? ORDER BY id""", (profile,)):
                stop()
                frames = traces(single, vec, folder, stamp, proof, entry[0], entry[4], profile, *entry[-2:])
                for rule, result in visit(db, src, vec, radio, acq, prefix, entry, frames):
                    records[rule].append((entry[6], result))
            for rule, data in records.items():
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
                    rows.extend(dict(rule=rule, **r) for r in summarize(profile, sky, *arrays, counts))
                db.commit()
        if proof or len(rows) != 120:
            raise ValueError('unmatched traces or missing summaries')


if __name__ == '__main__':
    execute(__doc__, 'projection_tie_motion_v1', ('prefix', 'source', 'schedule', 'vectors', 'clock', 'acquisition', 'archive'),
            ('projection_tie_motion', 'projection_tie_motion_study', 'projection_prefix', 'projection_prefix_study',
             'projection_wait', 'projection_wait_study', 'projection_anchors', 'projection_terms',
             'projection_sky', 'projection_encounter', 'projection_acquisition', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study', 'single_schedule', 'single_replay',
             'reserve_protocol'), run)
