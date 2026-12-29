"""Decompose the zero-offset error on unchanged KDAB report windows."""
from collections import defaultdict

import numpy as np

from .distinct_study import read
from .error_terms import TERMS, components, score
from .pixel_clock import DRAWS, EXTRA, optical, windows
from .pixel_clock_study import track
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

PANEL = (('same', 'shared'), ('same', 'known'), ('late100', 'shared'), ('late500', 'shared'))
DDL = """
CREATE TABLE errors(id INTEGER,scenario TEXT,arm TEXT,terms BLOB,
 PRIMARY KEY(id,scenario,arm)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.grid) as grid, read(a.vectors) as vectors:
        inherit(db, src, 'pixel_clock_v1', dict(terms=TERMS, panels=PANEL),
                ('grid', 'vectors', 'pixel_clock', 'pixel_clock_study', 'turn_study'))
        takes = list(src.execute("""SELECT t.id,t.rig,t.model,p.aircraft,t.passage,t.sky
                      FROM takes t JOIN passages p ON p.id=t.passage ORDER BY t.id"""))
        dims = (DRAWS, 12)
        for case, arm in PANEL:
            groups = defaultdict(list)
            data = {}
            for i, rig, model, actor, passage, sky in takes:
                stop()
                cfg = grid.execute('SELECT config FROM takes WHERE id=?', (i,)).fetchone()[0]
                truth = np.asarray(vectors.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                    WHERE config=? ORDER BY tick""", (cfg,)).fetchall(), float)
                r = src.execute("""SELECT age_s,kept,jitter_s,reported,noise,code,residual,direction
                    FROM measurements JOIN takes USING(id) JOIN packets USING(passage,scenario)
                    JOIN clocks USING(passage,scenario,arm) JOIN passages ON passages.id=takes.passage
                    WHERE takes.id=? AND scenario=? AND arm=?""", (i, case, arm)).fetchone()
                age = unpack(r[0], dims, '<f8')
                image, code = optical(track(grid, i), age, unpack(r[1], dims, 'u1').astype(bool))
                if not np.array_equal(code, unpack(r[5], dims, 'u1')):
                    raise ValueError('support mismatch')
                valid = code == 0
                jitter = unpack(r[2], dims, '<f8')
                feed = unpack(r[3], (*dims, 4), '<f8')
                noise = unpack(r[4], (*dims, 4), '<f8')
                terms = components(truth, image[..., :2], age, EXTRA[case], jitter, feed[..., :2], valid)
                np.testing.assert_allclose(terms[:, -1], windows(noise[..., :2], valid), atol=1.e-8, rtol=0.)
                db.execute('INSERT INTO errors VALUES (?,?,?,?)', (i, case, arm, pack(terms, '<f8')))
                data[i] = (terms, unpack(r[6], (DRAWS*3, 4), '<f8'), unpack(r[7], (DRAWS*3, 2), '<f8'))
                groups[rig, model, 'all', 'all', 'all'].append(i)
                groups[rig, model, actor, passage, 'all'].append(i)
                if rig == 'moving':
                    groups[rig, model, actor, passage, sky].append(i)
            for key, ids in groups.items():
                labels = dict(zip(('rig', 'model', 'aircraft', 'passage', 'sky'), key, strict=True))
                merged = [np.concatenate(x) for x in zip(*(data[i] for i in ids), strict=True)]
                for result in score(*merged):
                    rows.append(dict(**labels, scenario=case, arm=arm, recordings=len(ids), **result))
            db.commit()
    if db.execute('SELECT count(*) FROM errors').fetchone() != (500,):
        raise ValueError('incomplete decomposition')


if __name__ == '__main__':
    execute(__doc__, 'error_terms_v1', ('source', 'grid', 'vectors'),
            ('error_terms', 'error_terms_study', 'pixel_clock', 'pixel_clock_study', 'turn_study'), run)
