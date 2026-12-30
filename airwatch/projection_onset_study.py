"""Evaluate report-age effects on the first image-plane warning in a changed history."""
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, RECEIPTS
from .projection_onset import ARMS, DURATION, ONSET, STATUS, decide, rolling, scenarios, summarize
from .report_projection import CLOCKS, CUT
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,seed TEXT,rule_cut REAL);
CREATE TABLE exposures(id INTEGER REFERENCES views,clock TEXT,shape TEXT,axis TEXT,shift INTEGER,
 score BLOB,mask BLOB,outside BLOB,
 PRIMARY KEY(id,clock,shape,axis,shift)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,clock TEXT,shape TEXT,axis TEXT,shift INTEGER,rule TEXT,
 status BLOB,first_s BLOB,last_s BLOB,offset_m BLOB,
 PRIMARY KEY(id,clock,shape,axis,shift,rule),
 FOREIGN KEY(id,clock,shape,axis,shift) REFERENCES exposures) WITHOUT ROWID;
"""


def observations(source, i, name):
    s, c = source.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?', (i, name)).fetchone()
    slots = unpack(s, (DRAWS, 12), '<i2')
    code = unpack(c, (DRAWS, 12), 'u1')
    if not np.array_equal(slots >= 0, code == 0) or (slots > RECEIPTS*30).any():
        raise ValueError('bad or future exposure')
    values = np.full((481, 2), np.nan)
    for slot, x, y in source.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        values[slot] = x, y
    return values[slots], code


def verify(source, i, name, scores, masks):
    """Match original disjoint windows before onset and all fully shifted step windows."""
    for k, (shape, axis, m) in enumerate(ARMS):
        if shape == 'ramp':
            continue
        row = source.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND
                                axis=? AND shift=?""", (i, name, axis, m)).fetchone()
        at = 0 if shape == 'control' else 1
        ref = np.linalg.norm(unpack(row[0], (DRAWS, 3, 2), '<f8'), axis=-1)
        flags = unpack(row[1], (DRAWS, 3), 'u1')
        ref[:, 1:][(flags[:, 1:] & 8) == 0] = np.nan
        if not np.array_equal(masks[k, :, 4*at::4], flags[:, at:]):
            raise ValueError('different packet inclusion')
        np.testing.assert_allclose(scores[k, :, 4*at::4], ref[:, at:], rtol=0., atol=1.e-9, equal_nan=True)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.thresholds) as gates, read(a.projection) as src, read(a.source) as clock:
        settings = dict(arms=ARMS, clocks=CLOCKS, cut=CUT, onset_s=ONSET, ramp_s=DURATION,
                        codes=STATUS, draws=DRAWS, numpy=np.__version__, require_fresh=True)
        parent = inherit(db, src, 'report_projection_v1', settings, ('source', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'turn_study'))
        calibration, own = meta(gates), meta(db)['hashes']
        if (calibration['study'] != 'projection_thresholds_v1'
                or calibration['hashes']['source'] != own['projection']
                or calibration['hashes']['projection_thresholds_study'] != own['projection_thresholds_study']
                or parent['parent']['grid']['parent']['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('cutoff or geometry changed')
        results = defaultdict(list)
        for i, profile, passage, seed, camera in src.execute('SELECT id,profile,passage,seed,camera FROM views ORDER BY id'):
            stop()
            lens = lens_from_record(json.loads(camera), 0, True)
            threshold, training = gates.execute('SELECT cut,contributors FROM folds WHERE profile=? AND seed=?',
                                                (profile, seed)).fetchone()
            if i in json.loads(training):
                raise ValueError('test image contributes to own cutoff')
            db.execute('INSERT INTO views VALUES (?,?,?,?,?)', (i, profile, passage, seed, threshold))
            jitter = unpack(clock.execute('SELECT jitter_s FROM passages WHERE id=?',
                                           (passage,)).fetchone()[0], (DRAWS, 12), '<f8')
            for name, (scenario, _) in CLOCKS.items():
                measured = RECEIPTS-.5-EXTRA[scenario]+jitter
                reports, amount = scenarios(packets(clock, passage, name)[2], measured)
                anchors, code = observations(src, i, name)
                scores, mask, outside = rolling(lens, reports, anchors, code)
                verify(src, i, name, scores, mask)
                for k, arm in enumerate(ARMS):
                    db.execute('INSERT INTO exposures VALUES (?,?,?,?,?,?,?,?)',
                        (i, name, *arm, pack(scores[k], '<f8'), pack(mask[k], 'u1'), pack(outside[k], 'u1')))
                for policy, cut in [('fixed', CUT), ('train99', threshold)]:
                    status, first, last = decide(scores, mask, cut)
                    magnitude = np.where(first > 0, np.take_along_axis(amount, (first+3)[..., None],
                                                                      axis=-1)[..., 0], np.nan)
                    for k, arm in enumerate(ARMS):
                        fields = status[k], first[k], last[k], magnitude[k]
                        db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?)',
                            (i, name, *arm, policy, *(pack(x, 'u1') for x in fields[:3]), pack(fields[3], '<f8')))
                        results[profile, name, policy, *arm].append((*fields, np.full(DRAWS, passage)))
            if (i-15) % 20 == 0:
                db.commit()
                print('Scored', i-15, 'tracks', flush=True)
        for (profile, name, policy, shape, axis, shift), block in sorted(results.items()):
            fields = [np.concatenate(v) for v in zip(*block)]
            if len(block) != 55 or len(set(fields[-1])) != 9:
                raise ValueError('unbalanced view grid')
            rows.append(dict(profile=profile, clock=name, rule=policy, shape=shape, axis=axis, shift_m=shift,
                             **summarize(*fields)))
    if len(rows) != 272 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 14960:
        raise ValueError('incomplete onset study')


if __name__ == '__main__':
    execute(__doc__, 'projection_onset_v1', ('projection', 'thresholds', 'source'),
            ('projection_onset', 'projection_onset_study', 'report_projection', 'report_projection_study',
             'projection_thresholds_study', 'pixel_clock', 'turn_study'), run)
