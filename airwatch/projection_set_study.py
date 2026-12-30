"""Replay complete optical candidate sets against the shared report schedule."""
from collections import Counter
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_prefix import leaders
from .projection_set import compare, summarize
from .projection_sky import PROFILES, SKIES
from .projection_wait import ARMS, LOCK, SHAPE, Lock, associate, observations, score
from .projection_wait_study import reference, traces
from .report_projection import select
from .report_projection_study import CASES, CUT, packets
from .reserve_protocol import identifier
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,initial TEXT,winner INTEGER,slots BLOB,reason BLOB,mask BLOB,codes BLOB);
CREATE TABLE candidates(id INTEGER REFERENCES views,track INTEGER,slots BLOB,reason BLOB,
 delta BLOB,codes BLOB,PRIMARY KEY(id,track)) WITHOUT ROWID;
CREATE TABLE observations(id INTEGER,track INTEGER,slot INTEGER,ax REAL,ay REAL,width REAL,
 PRIMARY KEY(id,track,slot),FOREIGN KEY(id,track) REFERENCES candidates) WITHOUT ROWID;
"""


def visit(db, src, radio, motion, entry, frames):
    i, passage, config, profile, sig, seed, sky, camera, track, status, top, second, *_ = entry
    lens = lens_from_record(json.loads(camera), 0, True)
    first = select(frames)
    if first != Lock(track, status, top, second):
        raise ValueError('different initial selection')
    keys = sorted(leaders(frames, LOCK))
    tied = status == 'ambiguous'
    if (len(keys) > 1) != tied or (not tied and keys != ([] if track is None else [track])):
        raise ValueError('different acquisition')
    locks = [Lock(key, 'used', top, second) for key in keys]
    measured = [observations(frames, lock, LOCK) for lock in locks]
    age, retained, all_reports = packets(radio, passage, 'shared')
    reports = all_reports[[CASES.index(arm) for arm in ARMS]]
    _, baseline = reference(src, i, lens, reports, first, frames, age, retained)
    slots, reasons, _, mask, joint = baseline
    selected = baseline
    single = joint
    counts = dict(leaders=0, matched_by_winner=0, missing_other=0, different_exposure=0, common_reports=0)
    if keys:
        associations = [associate(lock, LOCK, rows, age, retained) for lock, rows in zip(locks, measured)]
        slots, reasons, mask, vectors, calls, joint = compare(lens, reports, associations)
    # The archived motion winner is consulted only after every set decision has been made.
    info = motion.execute("""SELECT initial,track,slots,reason,delta,mask,codes FROM views
                             WHERE rule='margin' AND id=?""", (i,)).fetchone()
    initial, winner, *stored = info
    if initial != status or (tied and winner not in keys) or (not tied and winner != track):
        raise ValueError('motion comparison unavailable')
    if keys:
        k = keys.index(winner)
        selected = score(lens, reports, locks[k], LOCK, measured[k], age, retained)
        single = calls[k]
        if tied:
            used = selected[1] == 0
            counts.update(leaders=len(keys), matched_by_winner=int(used.sum()),
                          missing_other=int((used & (reasons == 9)).sum()),
                          different_exposure=int((reasons == 10).sum()), common_reports=int((reasons == 0).sum()))
    for v, blob, dtype in zip(selected, stored, ('<i2', 'u1', '<f8', 'u1', 'u1'), strict=True):
        np.testing.assert_array_equal(v, unpack(blob, v.shape, dtype))
    if slots.shape != SHAPE or counts['matched_by_winner'] != sum(
            counts[z] for z in ('missing_other', 'different_exposure', 'common_reports')):
        raise ValueError('unaccounted receipts')
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (*entry[:7], initial, winner, pack(slots, '<i2'), pack(reasons, 'u1'),
                pack(mask, 'u1'), pack(joint, 'u1')))
    for j, key in enumerate(keys):
        raw, code, _ = associations[j]
        db.execute('INSERT INTO candidates VALUES (?,?,?,?,?,?)',
                   (i, key, pack(raw, '<i2'), pack(code, 'u1'), pack(vectors[j], '<f8'), pack(calls[j], 'u1')))
        db.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?)',
                       ((i, key, t, *point) for t, point in measured[j].items()))
    return (baseline[-1], selected[-1], single, joint, selected[-2], mask, tied, passage, seed, counts)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.schedule) as single, read(a.vectors) as vec,
          read(a.clock) as radio, read(a.motion) as motion):
        prior = inherit(db, motion, 'projection_tie_motion_v1',
                        dict(arms=ARMS, clock='shared', cut=CUT, frames=LOCK, code_shape=[len(ARMS), DRAWS, 3],
                             codes=['unavailable', 'all_quiet', 'all_warn', 'mixed'],
                             extra_reasons={'9': 'missing_candidate', '10': 'different_exposure'},
                             numpy=np.__version__),
                        ('source', 'vectors', 'clock', 'archive', 'schedule', 'projection_prefix',
                         'projection_tie_motion', 'projection_tie_motion_study', 'projection_wait',
                         'projection_wait_study', 'projection_anchors', 'projection_terms', 'projection_sky',
                         'projection_encounter', 'report_projection', 'report_projection_study', 'turn_study',
                         'pixel_clock', 'single_schedule', 'single_replay', 'reserve_protocol'))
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
                data.append((entry[6], visit(db, src, radio, motion, entry, frames)))
            for sky in ('all', *SKIES):
                stop()
                sample = [x for setting, x in data if sky == 'all' or setting == sky]
                arrays = [np.asarray(x) for x in zip(*(v[:-1] for v in sample), strict=True)]
                if (len(sample) != (55 if sky == 'all' else 11)
                        or len(set(arrays[-2])) != 9 or len(set(arrays[-1])) != 5):
                    raise ValueError('incomplete sample')
                counts = Counter()
                for v in sample:
                    counts.update(v[-1])
                rows.extend(summarize(profile, sky, *arrays, counts))
            db.commit()
        if proof or len(rows) != 60:
            raise ValueError('unmatched traces or missing summaries')


if __name__ == '__main__':
    execute(__doc__, 'projection_set_v1', ('motion', 'source', 'schedule', 'vectors', 'clock', 'archive'),
            ('projection_set', 'projection_set_study', 'projection_tie_motion', 'projection_tie_motion_study',
             'projection_prefix', 'projection_wait', 'projection_wait_study', 'projection_anchors',
             'projection_terms', 'projection_sky', 'projection_encounter', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study', 'single_schedule', 'single_replay',
             'reserve_protocol'), run)
