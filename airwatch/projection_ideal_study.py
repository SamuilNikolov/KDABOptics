"""Conditional forced choice on distinct simulated passages, independent of image support."""
import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS, EXTRA, GRID, RECEIPTS
from .projection_ideal import (CHANNELS, HORIZONS, LAGS, NAMES, RHO, SCHEDULES,
                               SIGMA, differences, evaluate, summarize)
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE passages(id INTEGER PRIMARY KEY,seed TEXT,draw_seed INTEGER,epoch BLOB,received BLOB);
CREATE TABLE means(id INTEGER REFERENCES passages,lag_ms INTEGER,delta BLOB,
 PRIMARY KEY(id,lag_ms)) WITHOUT ROWID;
CREATE TABLE results(id INTEGER,lag_ms INTEGER,receipts INTEGER,distance BLOB,error BLOB,
 PRIMARY KEY(id,lag_ms,receipts),FOREIGN KEY(id,lag_ms) REFERENCES means) WITHOUT ROWID;
"""
SHAPE = (DRAWS, len(RECEIPTS))


def one(source, radio, vec, item):
    i, draw_seed, jitter, kept, noise = item
    epoch = RECEIPTS-.5+unpack(jitter, SHAPE, '<f8')
    received = unpack(kept, SHAPE, 'u1').astype(bool)
    if not ((epoch-max(LAGS) >= GRID[0]) & (epoch <= GRID[-1])).all():
        raise ValueError('outside sampled trajectory')
    rows = source.execute('SELECT DISTINCT config,seed,epoch FROM views WHERE passage=?', (i,)).fetchall()
    expected = {j for j, in radio.execute("SELECT id FROM takes WHERE passage=? AND rig='fixed'", (i,))}
    observed = {j for j, in source.execute('SELECT id FROM views WHERE passage=?', (i,))}
    if expected != observed:
        raise ValueError('incompatible recording set')
    configs = {vec.execute('SELECT config FROM takes WHERE id=?', (j,)).fetchone()[0] for j in expected}
    if (not rows or configs != {r[0] for r in rows} or len({r[1] for r in rows}) != 1):
        raise ValueError('incompatible passage')
    trajectory = None
    for config, seed, saved in rows:
        np.testing.assert_array_equal(unpack(saved, SHAPE, '<f8'), epoch)
        values = np.asarray(vec.execute("""SELECT t_s,e,north,up,ve,vn FROM targets
                                         WHERE config=? ORDER BY tick""", (config,)).fetchall())
        np.testing.assert_allclose(values[:, 0], GRID, rtol=0., atol=1e-8)
        if trajectory is not None:
            np.testing.assert_array_equal(trajectory, values[:, 1:])
        trajectory = values[:, 1:]
    raw_error = unpack(noise, (*SHAPE, 4), '<f8')[..., :3]
    samples = {}
    for key, lag in EXTRA.items():
        t = epoch-lag
        samples[lag] = np.stack([np.interp(t, GRID, y) for y in trajectory.T], axis=-1)
        raw, = radio.execute('SELECT reported FROM packets WHERE passage=? AND scenario=?', (i, key)).fetchone()
        actual = unpack(raw, (*SHAPE, 4), '<f8')[..., :3]
        np.testing.assert_allclose(samples[lag][..., :3]+raw_error, actual, rtol=0., atol=1e-8)
    # Only the deterministic trajectories, indices and jitter enter the ideal calculation.
    return seed, epoch, received, samples


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as source, read(a.clock) as radio, read(a.vectors) as vec:
        inherit(db, source, 'projection_age_equivalence_v1',
                dict(contrasts=NAMES, channels=CHANNELS, schedules=SCHEDULES, lags_s=LAGS, sigma_m=SIGMA,
                     rho=RHO, horizons=HORIZONS, prior=.5, chance_if_empty=True,
                     order='contrast,schedule,coordinates,history,block', numpy=np.__version__),
                ('clock', 'vectors', 'projection_age_equivalence', 'projection_age_equivalence_study',
                 'pixel_clock', 'turn_study'))
        info = meta(radio)
        if (info['study'] != 'pixel_clock_v1' or info['settings']['rho'] != RHO
                or tuple(info['settings']['noise'][:3]) != SIGMA or info['settings']['draws'] != DRAWS
                or info['settings']['receipts_s'] != RECEIPTS.tolist()
                or info['hashes']['vectors'] != meta(db)['hashes']['vectors']):
            raise ValueError('different generator')
        samples, labels, masks = {}, [], []
        for item in radio.execute('SELECT id,seed,jitter_s,kept,noise FROM passages ORDER BY id'):
            stop()
            i = item[0]
            seed, epoch, mask, paths = one(source, radio, vec, item)
            db.execute('INSERT INTO passages VALUES (?,?,?,?,?)',
                       (i, seed, item[1], pack(epoch, '<f8'), pack(mask, 'u1')))
            samples[i] = paths
            labels.append(seed)
            masks.append(mask)
        if len(samples) != 9 or len(set(labels)) != 5:
            raise ValueError('incomplete panel')
        for lag in LAGS:
            ms = round(1000*lag)
            records = {h: [] for h in HORIZONS}
            for (i, path), keep in zip(samples.items(), masks, strict=True):
                stop()
                delta = differences(path[0][..., :3], path[lag][..., :3], path[0][..., 3:], lag)
                db.execute('INSERT INTO means VALUES (?,?,?)', (i, ms, pack(delta, '<f8')))
                for length in HORIZONS:
                    d, err = evaluate(delta, keep, length)
                    db.execute('INSERT INTO results VALUES (?,?,?,?,?)',
                               (i, ms, length, pack(d, '<f8'), pack(err, '<f8')))
                    records[length].append((d, err))
            for length in HORIZONS:
                stop()
                distance, errors = map(np.stack, zip(*records[length]))
                rows.extend(summarize(lag, length, np.stack(masks), distance, errors, np.array(labels)))
            db.commit()
        if len(rows) != 64:
            raise ValueError('incomplete output')


if __name__ == '__main__':
    execute(__doc__, 'projection_ideal_v1', ('source', 'clock', 'vectors'),
            ('projection_ideal', 'projection_ideal_study', 'projection_age_equivalence',
             'projection_age_equivalence_study', 'pixel_clock', 'turn_study'), run)
