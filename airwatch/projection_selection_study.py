"""Compare recording-wide and window-specific choices on identical simulated reports and images."""
import numpy as np

from .distinct_study import read
from .projection_encounter import code_blocks
from .projection_selection import ARMS, METRICS, POLICIES, SIDES, extrema, outcomes, summarize
from .projection_set import consensus, intersect
from .report_projection import CUT
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,initial TEXT,winner INTEGER,slots BLOB,reason BLOB,mask BLOB,codes BLOB);
CREATE TABLE candidates(id INTEGER REFERENCES views,track INTEGER,ordinal INTEGER,events BLOB,
 PRIMARY KEY(id,track), UNIQUE(id,ordinal)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER PRIMARY KEY REFERENCES views,counts BLOB,fixed BLOB,flexible BLOB);
"""


def visit(db, source, view):
    i, passage, *_, initial, winner, common, reason, mask, joint = view
    mask = unpack(mask, (96, 3), 'u1')
    items = source.execute('SELECT track,slots,reason,delta,codes FROM candidates WHERE id=? ORDER BY track',
                           (i,)).fetchall()
    tracks = [x[0] for x in items]
    if (len(items) not in (1, 2, 3) or initial != ('used' if len(items) == 1 else 'ambiguous')
            or winner not in tracks):
        raise ValueError('inconsistent candidate selection')
    frames, reasons, decisions = [], [], []
    for _, s, r, d, c in items:
        frames.append(unpack(s, (96, 12), '<i2'))
        reasons.append(unpack(r, (96, 12), 'u1'))
        vectors = unpack(d, (5, 96, 3, 2), '<f8')
        calls = np.stack([code_blocks(mask, v) for v in vectors])
        np.testing.assert_array_equal(calls, unpack(c, calls.shape, 'u1'))
        decisions.append(calls)
    slots, why = intersect(np.stack(frames), np.stack(reasons))
    np.testing.assert_array_equal(slots, unpack(common, slots.shape, '<i2'))
    np.testing.assert_array_equal(why, unpack(reason, why.shape, 'u1'))
    ok = (slots >= 0).reshape(96, 3, 4)
    if np.any((mask[..., None] & [1, 2, 4, 8] > 0) & ~ok):
        raise ValueError('contributing report without a common exposure')
    calls = np.stack(decisions)
    np.testing.assert_array_equal(consensus(calls), unpack(joint, calls.shape[1:], 'u1'))
    support, events = outcomes(calls)
    counts, fixed, flexible = extrema(events)
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', view)
    for k, key in enumerate(tracks):
        db.execute('INSERT INTO candidates VALUES (?,?,?,?)', (i, key, k, pack(events[k], 'i1')))
    db.execute('INSERT INTO decisions VALUES (?,?,?,?)',
               (i, pack(counts, '<i2'), pack(fixed, 'u1'), pack(flexible, 'u1')))
    return passage, len(items), support, events[tracks.index(winner)].sum(axis=(1, 2)), counts


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as source:
        settings = dict(arms=ARMS, metrics=METRICS, policies=POLICIES, sides=SIDES, numpy=np.__version__,
                        layout='events by metric, history, window. counts by policy, side, metric. '
                               'choices by side and metric, then history and window for flexible. '
                               'indices into candidates by ordinal, including placeholders when unavailable')
        prior = inherit(db, source, 'projection_set_v1', settings,
                        ('projection_set', 'projection_set_study', 'projection_encounter',
                         'report_projection', 'turn_study'))
        conf = prior['settings']
        if (conf['clock'] != 'shared' or conf['cut'] != CUT or conf['frames'] != 60
                or conf['arms'] != list(map(list, ARMS)) or conf['code_shape'] != [5, 96, 3]):
            raise ValueError('incompatible candidate archive')
        sample = []
        for view in source.execute("SELECT * FROM views WHERE profile='guarded' ORDER BY id"):
            stop()
            sample.append(visit(db, source, view))
        records = [np.stack(x) for x in zip(*sample, strict=True)]
        if (len(sample) != 55 or len(set(records[0])) != 9
                or np.bincount(records[1]).tolist() != [0, 40, 12, 3]):
            raise ValueError('incomplete panel')
        rows.extend(summarize(*records))


if __name__ == '__main__':
    execute(__doc__, 'projection_selection_v1', ('source',),
            ('projection_selection', 'projection_selection_study', 'projection_set', 'projection_set_study',
             'projection_encounter', 'report_projection', 'turn_study'), run)
