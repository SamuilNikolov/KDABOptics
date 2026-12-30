"""Reconstruct the archived optical comparisons and test a change from baseline."""
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, RECEIPTS
from .projection_change import ALL, ARMS, RULES, STATUS, compare, means, paired
from .projection_onset import scenarios, summarize
from .projection_onset_study import observations
from .report_projection import CLOCKS, CUT
from .report_projection_study import packets
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,seed TEXT);
CREATE TABLE windows(id INTEGER REFERENCES views,clock TEXT,shape TEXT,axis TEXT,shift INTEGER,
 delta BLOB,mask BLOB,outside BLOB,scores BLOB,status BLOB,first_s BLOB,last_s BLOB,
 trigger_m BLOB,first_support_s BLOB,
 PRIMARY KEY(id,clock,shape,axis,shift)) WITHOUT ROWID;
"""
SOURCES = ('projection', 'source', 'projection_onset', 'projection_onset_study',
           'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study')
FIELDS = ('status', 'first', 'last', 'trigger')
TYPES = dict(delta='<f8', mask='u1', outside='u1', scores='<f8', status='u1', first='u1',
             last='u1', trigger='<f8', first_support='u1')


def verify(parent, i, name, arm, record):
    values = parent.execute("""SELECT score,mask,outside,status,first_s,last_s,offset_m
        FROM exposures JOIN decisions USING (id,clock,shape,axis,shift)
        WHERE rule='fixed' AND id=? AND clock=? AND shape=? AND axis=? AND shift=?""",
        (i, name, *arm)).fetchone()
    for key, blob in zip(('scores', 'mask', 'outside', *FIELDS), values, strict=True):
        x = record[key] if key in ('mask', 'outside') else record[key][0]
        ref = unpack(blob, x.shape, TYPES[key])
        if key in ('scores', 'trigger'):
            np.testing.assert_allclose(x, ref, rtol=0., atol=1e-10, equal_nan=True)
        elif not np.array_equal(x, ref):
            raise ValueError('different mask or first decision')


def replay(parent, src, clock, lens, i, passage, name):
    jitter, = clock.execute('SELECT jitter_s FROM passages WHERE id=?', (passage,)).fetchone()
    epoch = RECEIPTS-.5-EXTRA[CLOCKS[name][0]]+unpack(jitter, (DRAWS, 12), '<f8')
    reports, amount = scenarios(packets(clock, passage, name)[2], epoch)
    take = [ALL.index(k) for k in ARMS]
    anchors, code = observations(src, i, name)
    delta, mask, outside = means(lens, reports[take], anchors, code)
    result = compare(delta, mask)
    first = result['first']
    result['trigger'] = np.where(first > 0, np.take_along_axis(
        amount[take][None], (first+3)[..., None], axis=-1)[..., 0], np.nan)
    support = np.isfinite(result['scores'][..., 1:])
    result['first_support'] = np.where(support.any(axis=-1), support.argmax(axis=-1)+1, 0)
    for j, arm in enumerate(ARMS):
        record = dict(delta=delta[j], mask=mask[j], outside=outside[j],
                      **{k: x[:, j] for k, x in result.items()})
        verify(parent, i, name, arm, record)
        yield arm, record


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.onset) as parent, read(a.projection) as src, read(a.source) as clock:
        prior = inherit(db, parent, 'projection_onset_v1',
                        dict(arms=ARMS, clocks=CLOCKS, cut=CUT, rules=RULES, codes=STATUS, draws=DRAWS,
                             units='1000 pixels / focal length', types=TYPES, numpy=np.__version__), SOURCES)
        if (prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py') or prior['settings']['cut'] != CUT):
            raise ValueError('incompatible geometry or threshold')
        for profile in ('guarded', 'bundled'):
            views = src.execute("""SELECT id,profile,passage,seed,camera FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            if len(views) != 55 or len({v[2] for v in views}) != 9 or len({v[3] for v in views}) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?)', [v[:4] for v in views])
            groups = np.repeat([v[2] for v in views], DRAWS)
            seeds = np.repeat([v[3] for v in views], DRAWS)
            for name in CLOCKS:
                items = defaultdict(list)
                for i, _, passage, _, camera in views:
                    stop()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    for arm, rec in replay(parent, src, clock, lens, i, passage, name):
                        db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (i, name, *arm, *(pack(rec[k], dtype) for k, dtype in TYPES.items())))
                        items[arm].append([rec[k] for k in FIELDS])
                for arm, records in items.items():
                    shape, axis, m = arm
                    data = [np.concatenate(v, axis=1) for v in zip(*records)]
                    key = dict(profile=profile, clock=name, shape=shape, axis=axis, shift_m=m)
                    for j, label in enumerate(RULES):
                        summary = summarize(*(x[j] for x in data), groups)
                        key.update({label+'_'+k: v for k, v in summary.items()})
                    for horizon in (4, 8):
                        rows.append(dict(key, **paired(*data[:2], m != 0, horizon, groups, seeds)))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 144 or db.execute('SELECT count(*) FROM windows').fetchone()[0] != 3960:
            raise ValueError('incomplete onset comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_change_v1', ('onset', 'projection', 'source'),
            ('projection_change', 'projection_change_study', *SOURCES[2:]), run)
