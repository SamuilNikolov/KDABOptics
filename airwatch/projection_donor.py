"""Reconstruct the analytical stereo observations used only for the age calibration."""
import argparse
from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import sqlite3

from .projection_pick import ROOT, read


TABLE = ROOT/'projection_donor.csv'
STAGES = {
    'stereo': ('ok', 'outside', 'lost', 'invalid'),
    'fit': ('ok', 'no_observation', 'too_few', 'short_span', 'scatter', 'speed', 'climb'),
    'turn': ('usable', 'few_calibration', 'short_span', 'weak_motion'),
    'aircraft': ('zero_turns', 'one_turn', 'two_turns'),
    'pool': ('three_aircraft', 'four_aircraft'),
}


def require(ok):
    if not ok:
        raise ValueError('inconsistent calibration observations')


def verify(rows):
    totals = {stage: {} for stage in STAGES}
    for r in rows:
        stage, outcome = r['stage'], r['outcome']
        require(set(r) == {'stage', 'outcome', 'count'} and stage in totals and outcome in STAGES[stage])
        n = int(r['count'])
        require(outcome not in totals[stage] and n >= 0 and str(n) == str(r['count']))
        totals[stage][outcome] = n
    for stage, keys in STAGES.items():
        require(set(totals[stage]) == set(keys))
    target, = [r for r in read(ROOT/'projection_clock_audit.csv') if r['scope'] == 'target_exclusion']
    n = int(target['measured'])
    require(n == int(target['scheduled']) == 5*6*16)
    require(sum(totals['stereo'].values()) == 10*6*601 and not totals['stereo']['lost'])
    require(sum(totals['fit'].values()) == 10*6*161)
    require(sum(totals['turn'].values()) == 2*n)
    aircraft = totals['aircraft']
    require(sum(aircraft.values()) == n)
    require(totals['turn']['usable'] == aircraft['one_turn'] + 2*aircraft['two_turns'])
    require(sum(totals['pool'].values()) == n)
    # A missing donor enters four of the five exclusions. No pool had fewer than three.
    require(4*aircraft['zero_turns'] == totals['pool']['three_aircraft'])
    def select(stem, **where):
        hits = [r for r in read(ROOT/(stem+'.csv')) if all(r[k] == v for k, v in where.items())]
        require(len(hits) == 1)
        return hits[0]
    fitted = select('turns', view='tele_uhd', condition='pixel', group='all', method='curve4')
    require(all(int(fitted[k]) == v for k, v in totals['fit'].items()))
    config = dict(path='turn', condition='pixel', shift='control', method='joint')
    motion = select('lag_motion', **config, fit='curve4', offset_s='0.5')
    require(int(motion['no_holdout']) == 0 and all(int(motion[k]) == v for k, v in totals['turn'].items()))
    pooled = select('lag_pool', **config, policy='median')
    require(int(pooled['scheduled']) == 2*n and int(pooled['few_donors']) == int(pooled['outside_grid']) == 0)
    return totals


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def reconstruct(root):
    import numpy as np
    from flight import Fleet
    from . import lag_simulation as feed, turn_study as turn
    from .lag_motion import METHODS, TICKS, TRAIN, align
    from .projection_clock_audit import calculate, holdout, METRICS, same

    def stop():
        if any((folder/'STOP').exists() for folder in (root, root.parent, root/'panel536', root/'clock12')):
            raise RuntimeError('stopped')

    def database(name):
        return closing(sqlite3.connect((root/(name+'-v1.sqlite')).resolve(strict=True).as_uri()+'?mode=ro', uri=True))

    def verify_file(db, key, path):
        hashes = json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        require(hashes[key] == digest(path))

    def add(stage, codes):
        require((codes >= 0).all() and (codes < len(STAGES[stage])).all())
        for j, key in enumerate(STAGES[stage]):
            counts[stage, key] += int((codes == j).sum())

    stop()
    counts = Counter()
    fleet = Fleet()
    base = Path(__file__).resolve().parents[1]
    with database('turn') as t, database('lag-motion') as m:
        for name in ('turn_study', 'turn_fit', 'pair_motion', 'pixel_capture'):
            verify_file(t, name, base/'airwatch'/(name+'.py'))
        for name in ('flight', 'optics', 'sitegeo'):
            verify_file(t, name, base/(name+'.py'))
        for name in ('lag_study', 'lag_simulation', 'lag_motion'):
            verify_file(m, name, base/'airwatch'/(name+'.py'))
        verify_file(t, 'circuits', base/'Data/circuits.json')
        for key in fleet.tracks:
            verify_file(t, key, base/'Data/Circuits'/(key+'.bin'))
        require(turn.VIEWS['tele_uhd'] == (3840, 2160, 24., 1) and turn.CONDITIONS['pixel'] == (.5, 0., 0., 0.))
        actors, ticks = {}, {}
        for i, aircraft, segment, seed, camera, truth in t.execute(
                'SELECT id,aircraft,segment,seed,cameras,truth FROM turns ORDER BY id'):
            stop()
            actors[i] = aircraft
            _, _, _, state, _, points = turn.trajectory(fleet, aircraft, segment)
            data = json.loads(camera)
            eyes = np.array(data['eyes'])
            require(abs(np.linalg.norm((eyes[1]-eyes[0])[:2])-250.) < 1e-8 and eyes[1, 2]-eyes[0, 2] == 60.)
            same(np.asarray(data['poses']), np.asarray([turn.aim(eye, points[0.][360]) for eye in eyes]))
            rng = np.random.default_rng(seed)
            noise = rng.normal(size=(2, 6, 601, 2))
            xyz, codes = turn.exposures(eyes, data['poses'], 'tele_uhd', 'pixel', points, noise, rng.random((6, 601)))
            def match(blob, value, dtype='<f4'):
                same(value.astype(dtype), turn.unpack(blob, value.shape, dtype))
            match(truth, state)
            x, flags = t.execute("""SELECT points,reason FROM observations
                WHERE id=? AND view='tele_uhd' AND condition='pixel'""", (i,)).fetchone()
            match(x, xyz)
            match(flags, codes, 'u1')
            add('stereo', codes)
            fit = turn.fit(xyz, turn.SLOTS, 'curve4')
            x, flags, samples = t.execute("""SELECT state,status,samples FROM trials
                WHERE id=? AND view='tele_uhd' AND condition='pixel' AND method='curve4'""", (i,)).fetchone()
            match(x, fit.state)
            match(flags, fit.status, 'u1')
            match(samples, fit.samples, 'u1')
            add('fit', fit.status)
            jitter, kept, errors = feed.randomize(i)
            radio, _ = feed.reports(state.astype('<f4'), 5, 'control', jitter, errors)
            x, mask, choices = m.execute("""SELECT observed, kept, choices FROM trials
                JOIN radio USING(id,path,offset_ticks,shift) JOIN noise USING(id)
                WHERE id=? AND path='turn' AND condition='pixel' AND fit='curve4'
                AND offset_ticks=5 AND shift='control'""", (i,)).fetchone()
            match(x, radio, '<f8')
            match(mask, kept, 'u1')
            optical = fit.state.astype('<f4')[..., :2].astype(float)
            timing = align(np.repeat(optical, 16, axis=0), np.tile(radio[:, :TRAIN], (6, 1, 1, 1)),
                           np.tile(kept[:, :TRAIN], (6, 1)))
            match(choices, timing.choice, 'i1')
            add('turn', timing.status)
            choice = timing.choice[:, METHODS.index('joint')]
            ticks[i] = np.where(choice >= 0, TICKS[choice], np.nan)
        for key in set(actors.values()):
            add('aircraft', np.sum([np.isfinite(ticks[i]) for i in actors if actors[i] == key], axis=0))
            _, grouped, pooled = holdout(actors, key, ticks)
            require(np.isfinite(pooled).all())
            add('pool', np.isfinite(grouped).sum(0)-3)

    stop()
    # Independently recover the delay in seconds and trace it through the exposure ledger.
    require([{k: str(v) for k, v in r.items()} for r in calculate(root)] == read(METRICS))
    return [dict(stage=s, outcome=o, count=counts[s, o]) for s in STAGES for o in STAGES[s]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path)
    parser.add_argument('--write', type=Path)
    args = parser.parse_args()
    require(not args.write or args.archives)
    if args.archives:
        rows = reconstruct(args.archives)
        verify(rows)
        if args.write:
            with args.write.open('x', encoding='utf-8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=['stage', 'outcome', 'count'], lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
        require(verify(rows) == verify(read(args.write or TABLE)))
    print(verify(read(args.write or TABLE)))


if __name__ == '__main__':
    main()
