"""One score threshold under an empirical 5% control budget on the same recordings."""
import json

import numpy as np

from .distinct_study import read
from .projection_common_threshold import boundary, compare, summarize, tail
from .projection_thresholds_study import panel
from .report_projection import CASES, CLOCKS, CUT
from .trial_archive import execute, inherit
from .turn_study import pack


DDL = """
CREATE TABLE samples(profile TEXT,clock TEXT,omitted INTEGER,recordings TEXT,boundary REAL,controls INTEGER,
 budget INTEGER,tied INTEGER,warnings INTEGER,PRIMARY KEY(profile,clock,omitted)) WITHOUT ROWID;
CREATE TABLE decisions(profile TEXT,clock TEXT,omitted INTEGER,axis TEXT,shift INTEGER,code BLOB,counts TEXT,
 PRIMARY KEY(profile,clock,omitted,axis,shift),FOREIGN KEY(profile,clock,omitted)
 REFERENCES samples(profile,clock,omitted)) WITHOUT ROWID;
"""


def evaluate(db, profile, clock, ids, groups, data, omit):
    keep = groups != omit
    recordings = [i for i, use in zip(ids, keep, strict=True) if use]
    samples = profile, clock, omit
    x, mask = data['control', 0]
    base, baseline = x[keep], mask[keep]
    limit = boundary(base)
    db.execute('INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?)',
               (*samples, json.dumps(recordings), limit['boundary'], limit['controls'],
                limit['budget'], limit['tied'], limit['control_warnings']))
    rows = {}
    codes = {}
    for key in CASES:
        y, pairs = data[key]
        codes[key], stats = compare(y[keep], pairs[keep], base, baseline, limit['boundary'])
        rows[key] = dict(**limit, **stats)
    for key, (passed, through) in tail(rows).items():
        rows[key].update(level_ok=passed, through_ok=through)
        db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',
                   (*samples, *key, pack(codes[key], 'u1'), json.dumps(rows[key])))
    return rows


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src:
        parent = inherit(db, src, 'report_projection_v1',
                         dict(cut=CUT, comparison='strictly_above_boundary', max_false=.05,
                              target=.90, min_coverage=2./3., cases=CASES, numpy=np.__version__,
                              codes=['missing', 'quiet', 'warned'], windows_per_view=288),
                         ('turn_study', 'report_projection', 'report_projection_study'))
        if parent['settings']['cut'] != CUT or parent['settings']['draws'] != 96:
            raise ValueError('incompatible original panel')
        for profile in ('guarded', 'bundled'):
            for clock in CLOCKS:
                stop()
                ids, _, _, groups, _, data = panel(src, profile, clock)
                if set(groups) != set(range(1, 10)):
                    raise ValueError('expected nine indexed passages')
                results = []
                for omit in range(10):
                    stop()
                    results.append(evaluate(db, profile, clock, ids, groups, data, omit))
                rows.extend(summarize(profile, clock, results))
                db.commit()
        if len(rows) != 264 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 2640:
            raise ValueError('incomplete set of sensitivity checks')


if __name__ == '__main__':
    execute(__doc__, 'projection_common_threshold_v1', ('source',),
            ('projection_common_threshold', 'projection_common_threshold_study', 'projection_thresholds_study',
             'report_projection', 'report_projection_study', 'turn_study'), run)
