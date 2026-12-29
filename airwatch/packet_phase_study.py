"""Move 1 Hz report epochs through a measured 10 Hz optical processing grid."""
import numpy as np

from .distinct_study import read
from .optical_cutoff import CODES, MODES, match
from .optical_cutoff_study import comparison
from .pixel_clock import (DRAWS, EXTRA, GRID, RECEIPTS, interpolate, noise, optical,
                          samples, simulate, windows)
from .pixel_clock_study import track
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

PHASES = tuple(range(0, 100, 10))
CASES = (('same', 'shared'), ('same', 'known'), ('late100', 'shared'))
DELAYS = (50, 100)
METHODS = ('instant', 'project')
DDL = """
CREATE TABLE results(id INTEGER,queue TEXT,scenario TEXT,arm TEXT,phase_ms INTEGER,
 delivery_ms INTEGER,mode TEXT,code BLOB,slot BLOB,residual BLOB,direction BLOB,
 PRIMARY KEY(id,queue,scenario,arm,phase_ms,delivery_ms,mode)) WITHOUT ROWID;
"""


def projection_errors(predicted, value, image, target, time):
    """Score the projected positions against true geometry and the later optical estimate."""
    ok, i, j, f = samples(time)
    if not ok[predicted].all():
        raise ValueError('prediction outside grid')
    truth = interpolate(target, i, j, f)
    errors = []
    for ref in (truth, image):
        mask = predicted & np.isfinite(ref).all(-1)
        errors.append(np.linalg.norm(value[mask, :2] - ref[mask, :2], axis=-1))
    return errors


def compare_origin(cutoff, key, arrays):
    expected = cutoff.execute("""SELECT code,slot,residual,direction FROM results
        WHERE id=? AND queue=? AND scenario=? AND arm=? AND delivery_ms=? AND mode=?""", key).fetchone()
    for a, blob, dtype in zip(arrays, expected, ('u1', '<i2', '<f8', '<f8'), strict=True):
        if not np.array_equal(a, unpack(blob, a.shape, dtype), equal_nan=True):
            raise ValueError('phase zero failed reference replay')


def run(a, db, stop, rows):
    db.executescript(DDL)
    config = dict(phases_ms=PHASES, delays_ms=DELAYS, cases=CASES, status=CODES,
                  modes={name: MODES[name] for name in METHODS})
    with read(a.cutoff) as prior, read(a.grid) as grid, read(a.source) as src, read(a.vectors) as truth:
        parent = inherit(db, prior, 'optical_cutoff_v1', config, ('source', 'grid', 'turn_study',
                         'pixel_clock', 'pixel_clock_report', 'pixel_clock_study', 'optical_cutoff_study'))
        if meta(db)['hashes']['vectors'] != parent['parent']['hashes']['vectors']:
            raise ValueError('different trajectory source')
        takes = dict(src.execute("SELECT id,passage FROM takes WHERE rig='moving' ORDER BY id"))
        if len(takes) != 15:
            raise ValueError('incomplete moving cohort')
        state = {i: track(grid, i) for i in takes}
        draws = {p: noise(p) for p in set(takes.values())}
        targets = {}
        for i in takes:
            cfg = grid.execute('SELECT config FROM takes WHERE id=?', (i,)).fetchone()[0]
            targets[i] = np.asarray(truth.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                WHERE config=? ORDER BY tick""", (cfg,)).fetchall(), float)
        for case, arm in CASES:
            ages = {p: unpack(t, (DRAWS, 12), '<f8') for p, t in src.execute(
                'SELECT passage,age_s FROM clocks WHERE scenario=? AND arm=?', (case, arm))}
            for phase in PHASES:
                stop()
                baseline, inputs = {}, {}
                for i, p in takes.items():
                    reports, direction = simulate(targets[i], draws[p], EXTRA[case]-phase/1000.)
                    shifted = ages[p]-phase/1000.
                    image, code = optical(state[i], shifted, draws[p].retained)
                    valid = code == 0
                    baseline[i] = code, windows(reports-image, valid), windows(direction, valid)
                    inputs[i] = reports, direction, image
                for queue in ('one', 'two'):
                    finishes = {i: unpack(t, GRID.shape, '<f8') for i, t in prior.execute(
                        'SELECT id,finish_s FROM sequences WHERE queue=?', (queue,))}
                    for delay in DELAYS:
                        for mode in METHODS:
                            now, errors = {}, []
                            for i, p in takes.items():
                                reports, direction, image = inputs[i]
                                result = match(state[i], finishes[i], ages[p], draws[p].retained,
                                               delay, mode, phase_ms=phase)
                                predicted = result.code == 6
                                used = (result.code == 0) | predicted
                                x = windows(reports-result.value, used)
                                y = windows(direction, used)
                                now[i] = result.code, x, y
                                errors.append(projection_errors(predicted, result.value, image, targets[i],
                                                                RECEIPTS-(ages[p]-phase/1000.)))
                                if phase == 0:
                                    compare_origin(prior, (i, queue, case, arm, delay, mode),
                                                   (result.code, result.slot, x, y))
                                db.execute('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                    (i, queue, case, arm, phase, delay, mode, pack(result.code, 'u1'),
                                     pack(result.slot, '<i2'), pack(x, '<f8'), pack(y, '<f8')))
                            stats = comparison(now, baseline, list(takes))
                            for name, values in zip(('truth', 'offline'), zip(*errors, strict=True), strict=True):
                                dist = np.concatenate(values)
                                stats[name+'_n'] = len(dist)
                                stats[name+'_mean_m'] = round(float(dist.mean()), 5) if len(dist) else None
                                stats[name+'_p95_m'] = round(float(np.quantile(dist, .95)), 5) if len(dist) else None
                            if stats['truth_n'] != stats['packets_predicted']:
                                raise ValueError('unscored projection')
                            rows.append(dict(queue=queue, scenario=case, arm=arm, phase_ms=phase,
                                             delivery_ms=delay, mode=mode, **stats))
                db.commit()
            print('Checked', case, arm, flush=True)
    if len(rows) != 240 or db.execute('SELECT count(*) FROM results').fetchone() != (3600,):
        raise ValueError('missing phases')


if __name__ == '__main__':
    execute(__doc__, 'packet_phase_v1', ('cutoff', 'source', 'grid', 'vectors'),
            ('pixel_clock', 'pixel_clock_report', 'pixel_clock_study', 'optical_cutoff',
             'optical_cutoff_study', 'packet_phase_study', 'turn_study'), run)
