"""Evaluate stereo calibration by passage on exactly paired states and packets."""
from collections import defaultdict

import numpy as np

from .anchor_depth_study import RULES, reports
from .depth_groups import summarize
from .distinct_study import read
from .pixel_clock import DRAWS, evaluate, optical, windows
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

PANELS = (('same', 'known'), ('same', 'shared'), ('late100', 'shared'), ('late500', 'strict'))
EVENTS = ('available', 'false', 'forward', 'backward', 'forward_reverse', 'backward_reverse')
DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,rig TEXT,sky TEXT,aircraft TEXT,seed TEXT,
 passage INTEGER,config TEXT,source TEXT,start_s REAL);
CREATE TABLE windows(id INTEGER REFERENCES takes,method TEXT,scenario TEXT,arm TEXT,
 codes BLOB,common BLOB,own BLOB,paired BLOB,reference BLOB,
 PRIMARY KEY(id,method,scenario,arm)) WITHOUT ROWID;
CREATE TABLE tallies(id INTEGER REFERENCES takes,method TEXT,scenario TEXT,arm TEXT,
 metric TEXT,unit TEXT,n INTEGER,current REAL,reference REAL,
 PRIMARY KEY(id,method,scenario,arm,metric)) WITHOUT ROWID;
CREATE VIEW analysis AS SELECT * FROM takes JOIN tallies USING(id);
"""


def flags(events):
    return pack(sum(events[k].astype('u1')*(1 << j) for j, k in enumerate(EVENTS)), 'u1')


def optical_effects(x, y, truth):
    use = np.isfinite(x[:, 0]) & np.isfinite(y[:, 0])
    def terms(state):
        a, b = state[use], truth[use]
        d = np.linalg.norm(a[:, :3]-b[:, :3], axis=1)
        speed = np.linalg.norm(a[:, 3:5], axis=1)-np.linalg.norm(b[:, 3:5], axis=1)
        return dict(position_m=d, height_m=abs(a[:, 2]-b[:, 2]), speed_mps=abs(speed),
                    large_error_pct=100.*(d >= 20.))
    a, b = terms(x), terms(y)
    for k in a:
        yield k, len(a[k]), float(a[k].sum()), float(b[k].sum())


def radio_effects(db, key, x, y, radio):
    age, kept, feed, unit = radio
    image, code = optical(x, age, kept)
    other, base = optical(y, age, kept)
    common = (code == 0) & (base == 0)
    def score(measurement, mask):
        return evaluate(windows(feed-measurement, mask), windows(unit, mask))
    own, old = score(image, code == 0), score(other, base == 0)
    paired, ref = score(image, common), score(other, common)
    if not np.array_equal(paired['available'], ref['available']):
        raise ValueError('unequal matched coverage')
    db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?)', (*key, pack(code, 'u1'),
               pack(common, 'u1'), flags(own), flags(paired), flags(ref)))
    for label in ('available', 'forward', 'backward', 'false'):
        yield label+'_scheduled_pct', len(own[label]), 100.*float(own[label].sum()), 100.*float(old[label].sum())
        if label != 'available':
            yield label+'_matched_pct', int(paired['available'].sum()), 100.*float(paired[label].sum()), 100.*float(ref[label].sum())


def run(a, db, stop, rows):
    db.executescript(DDL)
    settings = dict(panels=PANELS, events=EVENTS, reference='cap4', methods=RULES)
    with read(a.source) as src, read(a.grid) as grid, read(a.clock) as clock, read(a.vectors) as truth:
        # The clock archive is called "source" in the preceding study.
        prior = inherit(db, src, 'anchor_depth_v1', settings, ('grid', 'vectors', 'pixel_clock',
                        'anchor_depth_study', 'turn_study'))
        if prior['hashes']['source'] != meta(db)['hashes']['clock']:
            raise ValueError('different simulated reports')
        passage = dict(clock.execute("SELECT id,passage FROM takes"))
        groups = defaultdict(list)
        query = """SELECT id,rig,sky,aircraft,seed,config,source,start_s FROM takes
                   WHERE profile='guarded' ORDER BY id"""
        for i, rig, sky, actor, seed, config, source, start in grid.execute(query):
            stop()
            p = passage[i]
            db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?)',
                       (i, rig, sky, actor, seed, p, config, source, start))
            states = {k: unpack(x, (131, 6), '<f8') for k, x in src.execute(
                'SELECT method,state FROM trials WHERE id=?', (i,))}
            target = np.asarray(truth.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                WHERE config=? ORDER BY tick""", (config,)).fetchall())
            for case, arm in (('optical', 'none'), *PANELS):
                if arm != 'none':
                    radio = reports(clock, p, case)
                    age = clock.execute('SELECT age_s FROM clocks WHERE passage=? AND scenario=? AND arm=?',
                                        (p, case, arm)).fetchone()[0]
                    radio = (unpack(age, (DRAWS, 12), '<f8'), *radio[1:])
                for method in RULES:
                    key = (i, method, case, arm)
                    pair = (states[method], states['cap4'])
                    terms = (optical_effects(*pair, target) if arm == 'none' else
                             radio_effects(db, key, *pair, radio))
                    for metric, n, current, previous in terms:
                        unit = ('percent' if metric.endswith('_pct') else
                                'm/s' if metric.endswith('_mps') else 'm')
                        db.execute('INSERT INTO tallies VALUES (?,?,?,?,?,?,?,?,?)',
                                   (*key, metric, unit, n, current, previous))
                        groups[rig, method, case, arm, metric, unit].append((p, seed, n, current, previous))
            db.commit()
    labels = ('rig', 'method', 'scenario', 'arm', 'metric', 'unit')
    for key, records in groups.items():
        summary = summarize(records)
        expected = (15, 5) if key[0] == 'moving' else (55, 9)
        if (len(records), summary['scheduled_passages']) != expected:
            raise ValueError('incomplete groups')
        rows.append(dict(zip(labels, key, strict=True), **summary))
    if len(rows) != 704 or db.execute('SELECT count(*) FROM windows').fetchone() != (3080,):
        raise ValueError('incomplete paired comparisons')


if __name__ == '__main__':
    execute(__doc__, 'depth_groups_v1', ('source', 'grid', 'clock', 'vectors'),
            ('depth_groups', 'depth_group_study', 'pixel_clock', 'anchor_depth_study', 'turn_study'), run)
