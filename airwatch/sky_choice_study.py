"""Evaluate image-only lighting selection under held-out seeds and color perturbations."""
import json
from time import perf_counter_ns

import cv2
import numpy as np

from .anchor_depth import adjust
from .anchor_depth_study import Take, describe, fit, measurements, reports, score
from .distinct_study import read
from .reserve_protocol import digest, identifier
from .sky_choice import EPS, GAINS, RULES, SKIES, Record, choose, descriptor, templates
from .sky_transfer_study import MODELS, PRESETS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

DDL = """
CREATE TABLE features(id INTEGER,gain TEXT,r REAL,g REAL,b REAL,ms REAL,
 PRIMARY KEY(id,gain)) WITHOUT ROWID;
CREATE TABLE folds(seed TEXT PRIMARY KEY, training TEXT, bank TEXT);
CREATE TABLE predictions(id INTEGER,gain TEXT,selector TEXT,predicted TEXT,weights TEXT,
 PRIMARY KEY(id,gain,selector),FOREIGN KEY(id,gain) REFERENCES features) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,original INTEGER,gain TEXT,selector TEXT,model TEXT,
 state BLOB,reason BLOB,PRIMARY KEY(id,gain,selector,model),
 FOREIGN KEY(original,gain,selector) REFERENCES predictions) WITHOUT ROWID;
"""


def first(base, sha):
    if not (base/'complete').is_file():
        raise ValueError('incomplete capture')
    observed = identifier([[digest(base/eye/k) for k in ('capture.json', 'frames.mjpg')]
                           for eye in ('0', '1')])
    if observed != sha:
        raise ValueError('changed imagery')
    source = base/'0'
    slot, off, n, _ = json.loads((source/'capture.json').read_bytes())['frames'][0]
    if slot != 0 or off != 0 or n <= 0:
        raise ValueError('no first frame')
    with (source/'frames.mjpg').open('rb') as stream:
        data = stream.read(n)
    t = perf_counter_ns()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_REDUCED_COLOR_8)
    if img is None:
        raise ValueError('bad JPEG')
    return img, (perf_counter_ns()-t)*1.e-6


def predict(a, db, grid, stop):
    samples, items, links = [], {}, {}
    for i, cohort, seed, config, sky, sha in grid.execute("""SELECT id,cohort,seed,config,sky,source
               FROM takes WHERE profile='guarded' AND rig='fixed' ORDER BY id"""):
        stop()
        if cohort not in ('original', 'new') or sky not in SKIES or sha in links:
            raise ValueError('invalid fixed grid')
        base = getattr(a, cohort).parent/'pair'/f'{config}_{sky}_1'
        img, decode = first(base, sha)
        links[sha] = (i, seed, config, sky)
        for gain in GAINS:
            t = perf_counter_ns()
            items[i, gain] = x = descriptor(img, gain)
            ms = decode+(perf_counter_ns()-t)*1.e-6
            db.execute('INSERT INTO features VALUES (?,?,?,?,?,?)', (i, gain, *x, ms))
        samples.append(Record(i, seed, sky, items[i, 'original']))
    if len(samples) != 55:
        raise ValueError('missing capture')
    result = {}
    for seed in sorted({r.seed for r in samples}):
        stop()
        bank, training = templates(samples, seed)
        db.execute('INSERT INTO folds VALUES (?,?,?)', (seed, json.dumps(training), json.dumps(bank.tolist())))
        for r in samples:
            if r.seed != seed:
                continue
            if r.i in training:
                raise ValueError('evaluation leakage')
            for gain in GAINS:
                for method, w in choose(items[r.i, gain], bank).items():
                    guess = SKIES[w.argmax()]
                    result[r.i, gain, method] = w
                    db.execute('INSERT INTO predictions VALUES (?,?,?,?,?)',
                               (r.i, gain, method, guess, json.dumps(w.tolist())))
    return samples, links, result


def run(a, db, stop, rows):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with (read(a.depth) as depth, read(a.source) as clock, read(a.grid) as grid, read(a.moving) as moving,
          read(a.cues) as cues, read(a.vectors) as vectors, read(a.transfer) as reference):
        settings = dict(skies=SKIES, rules=RULES, gains=GAINS, eps=EPS, slot=0, eye=0,
                        rows=22, models=MODELS, scenario='same', arm='shared', opencv=cv2.__version__,
                        numpy=np.__version__)
        inherit(db, reference, 'sky_transfer_v1', settings, ('depth', 'source', 'grid', 'moving', 'cues',
                'vectors', 'sky_transfer_study', 'anchor_depth', 'anchor_depth_study', 'pixel_clock',
                'turn_study', 'grid_fit', 'stereo_stream'))
        if SKIES != PRESETS:
            raise ValueError('different training labels')
        fixed, links, guesses = predict(a, db, grid, stop)
        print('Extracted and classified', len(fixed), 'reference skies', flush=True)
        passage = dict(clock.execute('SELECT id,passage FROM takes'))
        takes = [Take(*row, passage[row[0]]) for row in grid.execute("""SELECT id,rig,sky,seed,aircraft,
            start_s,config,first_slot,original_id FROM takes WHERE rig='moving' ORDER BY id""")]
        states, target, radio, matches = {}, {}, {}, {}
        for t in takes:
            stop()
            i = t.i
            sha, = grid.execute('SELECT source FROM takes WHERE id=?', (i,)).fetchone()
            original, *key = links[sha]
            if key != [t.seed, t.config, t.sky]:
                raise ValueError('wrong camera A')
            matches[i] = original
            slots, raw, _, _, geometry = measurements(t, None, moving, cues)
            missing = {s for s, in grid.execute("SELECT slot FROM fits WHERE id=? AND status='no_image'", (i,))}
            trained = {s: json.loads(m) for s, m in depth.execute(
                'SELECT sky,model FROM models WHERE seed=?', (t.seed,))}
            target[i] = np.asarray(vectors.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                WHERE config=? ORDER BY tick""", (t.config,)).fetchall())
            radio[i] = reports(clock, t.passage, 'same')
            states[i] = {}
            for model in MODELS:
                controls = {s: (unpack(x, (131, 6), '<f8'), unpack(z, (131,), 'u1'))
                            for s, x, z in reference.execute('SELECT preset,state,reason FROM trials WHERE id=? AND model=?',
                                                            (i, model))}
                states[i][model] = controls['known'][0]
                points = np.stack([adjust(raw, geometry, trained[s], model) for s in SKIES])
                for gain in GAINS:
                    for method in RULES:
                        w = guesses[original, gain, method]
                        if method == 'mixture':
                            stop()
                            x, z = fit(t, slots, np.einsum('s,sij->ij', w, points), missing)
                        else:
                            x, z = controls[SKIES[w.argmax()]]
                        states[i][model, gain, method] = x
                        db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?)',
                                   (i, original, gain, method, model, pack(x, '<f8'), pack(z, 'u1')))
            db.commit()
        if len(set(matches.values())) != 15:
            raise ValueError('incomplete rotating subset')
        def combine(panel, ids):
            return {k: np.concatenate([panel[i][k] for i in ids]) for k in panel[ids[0]]}
        for model in MODELS:
            old = {i: score(states[i][model], radio[i]) for i in states}
            for gain in GAINS:
                stop()
                for method in RULES:
                    def correct(i, sky):
                        return int(SKIES[guesses[i, gain, method].argmax()] == sky)
                    variant = {i: group[model, gain, method] for i, group in states.items()}
                    results = {i: score(variant[i], radio[i]) for i in variant}
                    for sky in ['all', *sorted({t.sky for t in takes})]:
                        ids = [t.i for t in takes if sky in (t.sky, 'all')]
                        group = [r for r in fixed if sky in (r.sky, 'all')]
                        stats = describe(np.concatenate([variant[i] for i in ids]),
                                         np.concatenate([states[i][model] for i in ids]),
                                         np.concatenate([target[i] for i in ids]),
                                         combine(results, ids), combine(old, ids))
                        rows.append(dict(model=model, gain=gain, selector=method, sky=sky, fixed=len(group),
                            fixed_correct=sum(correct(r.i, r.sky) for r in group), moving=len(ids),
                            moving_correct=sum(correct(matches[t.i], t.sky) for t in takes if t.i in ids), **stats))
    if len(rows) != 160 or db.execute('SELECT count(*) FROM trials').fetchone() != (600,):
        raise ValueError('missing choices')


if __name__ == '__main__':
    execute(__doc__, 'sky_choice_v1', ('transfer', 'depth', 'source', 'grid', 'moving', 'cues', 'vectors',
            'original', 'new'), ('sky_choice', 'sky_choice_study', 'sky_transfer_study', 'anchor_depth',
            'anchor_depth_study', 'pixel_clock', 'turn_study', 'grid_fit', 'stereo_stream', 'reserve_protocol'), run)
