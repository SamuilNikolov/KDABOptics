"""Timing-channel sensitivity conditional on the original loss and jitter schedules."""
import numpy as np

from .distinct_study import read
from .projection_ideal import CHANNELS, HORIZONS, LAGS, NAMES, SCHEDULES
from .projection_time_information import FRACTION, SD_MS, evaluate, probabilities, summarize
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE timing(id INTEGER,lag_ms INTEGER,receipts INTEGER,seed TEXT,observations BLOB,
 position_distance BLOB,position_error BLOB,time_distance BLOB,time_error BLOB,joint_error BLOB,
 PRIMARY KEY(id,lag_ms,receipts)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as source:
        parent = inherit(db, source, 'projection_ideal_v1',
                         dict(sd_ms=SD_MS, shared_fraction=FRACTION, order='sd,share,draw,block',
                              timestamps='added age, Gaussian timing errors independent of position errors',
                              coordinates='xyz', schedule='received', contrast='velocity', numpy=np.__version__),
                         ('projection_ideal', 'projection_ideal_study', 'pixel_clock', 'turn_study'))
        settings = parent['settings']
        for field, labels in (('contrasts', NAMES), ('channels', CHANNELS), ('schedules', SCHEDULES),
                              ('horizons', HORIZONS), ('lags_s', LAGS)):
            if settings[field] != list(labels):
                raise ValueError('different reference inputs')
        if settings['prior'] != .5:
            raise ValueError('different prior')
        for lag in LAGS:
            ms = round(1000*lag)
            for length in HORIZONS:
                shape = (len(NAMES), len(SCHEDULES), len(CHANNELS), 96, 12//length)
                pos = (NAMES.index('velocity'), SCHEDULES.index('received'), CHANNELS.index('xyz'))
                data = []
                for i, seed, mask, d, p in source.execute("""SELECT id,seed,received,distance,error
                        FROM passages JOIN results USING(id) WHERE lag_ms=? AND receipts=? ORDER BY id""",
                        (ms, length)):
                    stop()
                    kept = unpack(mask, (96, 12), 'u1')
                    if np.any(kept > 1):
                        raise ValueError('invalid receipts')
                    count = kept.reshape(96, -1, length).sum(-1)
                    position = unpack(d, shape, '<f8')[pos]
                    error = unpack(p, shape, '<f8')[pos]
                    np.testing.assert_array_equal(probabilities(position), error)
                    time, alone, both = evaluate(count, position, lag)
                    db.execute('INSERT INTO timing VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (i, ms, length, seed, pack(count, 'u1'), pack(position, '<f8'),
                                pack(error, '<f8'), pack(time, '<f8'), pack(alone, '<f8'), pack(both, '<f8')))
                    data.append((count, error, alone, both, seed))
                if len(data) != 9 or len({v[-1] for v in data}) != 5:
                    raise ValueError('incomplete panel')
                rows.extend(summarize(length, lag, *(np.asarray(q) for q in zip(*data, strict=True))))
                db.commit()
        if len(rows) != 60:
            raise ValueError('incomplete output')


if __name__ == '__main__':
    execute(__doc__, 'projection_time_information_v1', ('source',),
            ('projection_time_information', 'projection_time_information_study',
             'projection_ideal', 'projection_ideal_study', 'pixel_clock', 'turn_study'), run)
