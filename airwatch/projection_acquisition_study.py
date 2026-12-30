"""Compare the original optical measurements to planned image times in the same cameras."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_acquisition import ARMS, CUT, GRID, SHAPE, STAGES, replay, schedule, summarize
from .projection_sky import PROFILES, SKIES
from .report_projection_study import CASES, packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,status TEXT,planned BLOB,reason BLOB,actual BLOB,observed_reason BLOB,
 masks BLOB,vectors BLOB,codes BLOB,UNIQUE(profile,config,sky));
"""


def visit(src, anchors, radio, vec, entry):
    i, group, config, profile, sig, seed, sky, status, slots, reason, masks, codes = entry
    source = src.execute('SELECT passage,config,profile,signature,seed,sky,status,camera FROM views WHERE id=?',
                         (i,)).fetchone()
    if source[:-1] != entry[1:8]:
        raise ValueError('different view')
    lens = lens_from_record(json.loads(source[-1]), 0, True)
    trajectory = np.asarray(vec.execute(
        'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall())
    np.testing.assert_allclose(trajectory[:, 0], GRID, atol=1e-7, rtol=0.)
    age, kept, shifted = packets(radio, group, 'shared')
    reports = shifted[[CASES.index(arm) for arm in ARMS]]
    plan = schedule(lens, trajectory[:, 1:], age, kept)
    obs = anchors.execute("""SELECT slots,reason,reference,measured FROM exposures
        WHERE id=? AND clock='shared'""", (i,)).fetchone()
    if obs[:2] != (slots, reason):
        raise ValueError('different exposure history')
    images = [unpack(x, (*SHAPE, 2), '<f8') for x in obs[2:]]
    mask, vectors, calls = replay(lens, reports, plan, status == 'used', unpack(reason, SHAPE, 'u1'), *images)
    np.testing.assert_array_equal(mask[-1], unpack(masks, mask[-1].shape, 'u1'))
    np.testing.assert_array_equal(calls[-1], unpack(codes, calls[-1].shape, 'u1'))
    for j, (axis, m) in enumerate(ARMS):
        ref, measured = anchors.execute("""SELECT reference,measured FROM decisions
            WHERE id=? AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
        for k, x in [(-2, ref), (-1, measured)]:
            prior = unpack(x, vectors[k, j].shape, '<f8')
            np.testing.assert_allclose(vectors[k, j], prior, atol=1e-10, rtol=0.)
            np.testing.assert_array_equal(calls[k, j] == 2, np.linalg.norm(prior, axis=-1) >= CUT)
    return (*entry[:8], pack(plan[0], '<i2'), pack(plan[1], 'u1'), slots, reason,
            pack(mask, 'u1'), pack(vectors, '<f8'), pack(calls, 'u1')), mask, calls, vectors[0]


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.sky) as skydb, read(a.source) as src, read(a.clock) as radio,
          read(a.anchors) as anchors, read(a.vectors) as vec):
        prior = inherit(db, skydb, 'projection_sky_v1',
                        dict(arms=ARMS, clock='shared', cut=CUT, stages=STAGES, fps=30,
                             code_shape=[5, 5, 96, 3], codes=['unavailable', 'quiet', 'warning'],
                             units='1000 pixels / focal length in pixels', numpy=np.__version__),
                        ('source', 'clock', 'vectors', 'projection_sky', 'projection_sky_study',
                         'projection_anchors', 'projection_terms', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'turn_study'))
        ref = meta(anchors)
        if (ref['study'] != 'projection_anchors_v1' or prior['settings']['arms'] != list(map(list, ARMS))
                or ref['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or any(ref['hashes'][k] != prior['hashes'][k] for k in ('source', 'clock', 'vectors'))):
            raise ValueError('different reference inputs')
        templates = {}
        for profile in PROFILES:
            for sky in SKIES:
                entries = skydb.execute("""SELECT id,passage,config,profile,signature,seed,sky,status,
                    slots,reason,masks,codes FROM views WHERE profile=? AND sky=? ORDER BY config""",
                    (profile, sky)).fetchall()
                groups = np.array([v[1] for v in entries])
                seeds = np.array([v[5] for v in entries])
                if len(entries) != 11 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                    raise ValueError('incomplete panel')
                masks, codes = [], []
                for entry in entries:
                    stop()
                    record, mask, calls, planned = visit(src, anchors, radio, vec, entry)
                    config = entry[2]
                    expected = templates.setdefault(config, (record[8], mask[0], planned))
                    if record[8] != expected[0]:
                        raise ValueError('planned exposure mismatch')
                    np.testing.assert_array_equal(mask[0], expected[1])
                    np.testing.assert_array_equal(planned, expected[2])
                    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', record)
                    masks.append(mask)
                    codes.append(calls)
                rows.extend(summarize(profile, sky, np.stack(masks, axis=1), np.stack(codes, axis=2),
                                      groups, seeds))
                db.commit()
        if len(templates) != 11 or len(rows) != 250:
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_acquisition_v1', ('sky', 'source', 'clock', 'anchors', 'vectors'),
            ('projection_acquisition', 'projection_acquisition_study', 'projection_sky', 'projection_sky_study',
             'projection_terms', 'projection_anchors', 'report_projection', 'report_projection_study',
             'pixel_clock', 'turn_study'), run)
