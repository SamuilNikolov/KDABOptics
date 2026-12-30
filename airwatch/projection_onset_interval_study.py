"""Test onset deadlines across every fixed camera offset in the specified intervals."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, RECEIPTS
from .projection_interval import RATE, WIDE
from .projection_onset import ARMS, DURATION, ONSET, STATUS, decide, rolling, scenarios
from .projection_onset_interval import CASES, HORIZONS, REASONS, summarize
from .report_projection import CLOCKS, CUT
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE comparisons(id INTEGER REFERENCES views,clock TEXT,mask BLOB,code BLOB,status BLOB,
 first_s BLOB,update_s BLOB,last_s BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, original, radio, source, prior, row, name):
    i, passage, config, profile, sig, seed, sky = row
    if prior.execute('SELECT profile,passage,seed FROM views WHERE id=?', (i,)).fetchone() != (profile, passage, seed):
        raise ValueError('wrong recording')
    camera, = original.execute('SELECT camera FROM views WHERE id=?', (i,)).fetchone()
    lens = lens_from_record(json.loads(camera), 0, True)
    jitter = unpack(radio.execute('SELECT jitter_s FROM passages WHERE id=?', (passage,)).fetchone()[0],
                    (DRAWS, 12), '<f8')
    measured = RECEIPTS-.5-EXTRA[CLOCKS[name][0]]+jitter
    reports = scenarios(packets(radio, passage, name)[2], measured)[0][[ARMS.index(u) for u in CASES]]
    keys = i, name
    s, r = source.execute('SELECT slots,reason FROM comparisons WHERE id=? AND clock=?', keys).fetchone()
    slots = unpack(s, (len(WIDE)*DRAWS, 12), '<i2')
    reason = unpack(r, slots.shape, 'u1')
    if not np.array_equal(slots >= 0, reason == 0) or (slots > RECEIPTS*30).any() or (slots < -1).any():
        raise ValueError('incompatible frame times')
    coords = np.full((481, 2), np.nan)
    for slot, x, y in original.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        coords[slot] = x, y
    shape = (len(CASES), len(WIDE), DRAWS)
    scores, mask, _ = rolling(lens, np.tile(reports, (1, len(WIDE), 1, 1)), coords[slots], reason)
    status, first, last = (x.reshape(shape) for x in decide(scores, mask, CUT))
    mask = mask.reshape(*shape, 9)
    scores = scores.reshape(mask.shape)
    update = np.where(status >= 3, np.isfinite(scores[..., 1:]).argmax(-1)+1, 0).astype('u1')
    code = np.where(np.isfinite(scores), 1+(scores >= CUT), 0).astype('u1')
    for j, arm in enumerate(CASES):
        key = (*keys, *arm)
        results = prior.execute("""SELECT status,first_s,last_s FROM decisions WHERE id=? AND clock=?
                                AND shape=? AND axis=? AND shift=? AND rule='fixed'""", key).fetchone()
        check = prior.execute("""SELECT score,mask FROM exposures WHERE id=? AND clock=?
                              AND shape=? AND axis=? AND shift=?""", key).fetchone()
        for value, blob, dtype in zip((scores, mask, status, first, last), (*check, *results),
                                      ('<f8', 'u1', 'u1', 'u1', 'u1'), strict=True):
            actual = value[j, WIDE.index(0)]
            np.testing.assert_array_equal(actual, unpack(blob, actual.shape, dtype))
    db.execute('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?,?)',
               (*keys, *(pack(x, 'u1') for x in (mask, code, status, first, update, last))))
    return status, first, update


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.source) as source, read(a.onset) as prior:
        parent = inherit(db, source, 'projection_interval_v1',
                         dict(arms=CASES, offsets=WIDE, ticks_per_s=RATE, cut=CUT, onset=ONSET, ramp=DURATION,
                              deadlines=HORIZONS, codes=STATUS, loss_order=REASONS, numpy=np.__version__),
                         ('clock', 'original', 'projection_interval', 'projection_interval_study',
                          'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        other, own = meta(prior), meta(db)['hashes']
        if (other['study'] != 'projection_onset_v1' or other['hashes']['projection'] != own['original']
                or other['hashes']['source'] != own['clock'] or other['settings']['cut'] != CUT
                or any(own[k] != other['hashes'][k] for k in ('projection_onset', 'projection_onset_study'))
                or parent['settings']['offsets'] != list(WIDE) or parent['settings']['ticks_per_s'] != RATE
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('different clock, onset or lens')
        for profile in ('guarded', 'bundled'):
            views = source.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', views)
            for name in ('shared', 'late100'):
                records = []
                for item in views:
                    stop()
                    records.append(visit(db, original, radio, source, prior, item, name))
                stop()
                rows.extend(summarize(profile, name, *map(np.stack, zip(*records)), groups, seeds))
                db.commit()
                print('Checked', profile, name, flush=True)
        if len(rows) != 80 or db.execute('SELECT count(*) FROM comparisons').fetchone() != (220,):
            raise ValueError('incomplete replay')


if __name__ == '__main__':
    execute(__doc__, 'projection_onset_interval_v1', ('source', 'clock', 'original', 'onset'),
            ('projection_onset_interval', 'projection_onset_interval_study', 'projection_interval',
             'projection_interval_study', 'projection_onset', 'projection_onset_study', 'projection_terms',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
