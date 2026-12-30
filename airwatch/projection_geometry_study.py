"""Stratify frozen comparisons by ideal geometry without changing any selection or decision."""
from collections import Counter, defaultdict
from dataclasses import astuple
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_geometry import ARMS, CATEGORIES, CUT, EDGES, TIMES, compare, describe, intervals, strata, summary
from .trial_archive import execute, inherit
from .turn_study import unpack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,config TEXT,cohort TEXT,sky TEXT,fov INTEGER);
CREATE TABLE geometry(id INTEGER REFERENCES views,epoch INTEGER,axis TEXT,shift INTEGER,
 range_m REAL,depth_m REAL,px_per_m REAL,acute_deg REAL,ideal_px REAL,ideal_scaled REAL,
 inside INTEGER,shifted_inside INTEGER,PRIMARY KEY(id,epoch,axis,shift)) WITHOUT ROWID;
CREATE TABLE bins(id INTEGER,epoch INTEGER,axis TEXT,shift INTEGER,factor TEXT,level TEXT,
 PRIMARY KEY(id,epoch,axis,shift,factor),
 FOREIGN KEY(id,epoch,axis,shift) REFERENCES geometry) WITHOUT ROWID;
"""


def trial(src, i, axis, m):
    x, flags = src.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock='shared' AND
                            axis=? AND shift=?""", (i, axis, m)).fetchone()
    scores = np.linalg.norm(unpack(x, (96, 3, 2), '<f8'), axis=2)
    return list(zip(scores.T, unpack(flags, (96, 3), 'u1').T, strict=True))


def collect(db, src, vectors, pairs, profile, stop):
    bins = defaultdict(list)
    cohorts = Counter()
    for i, original, passage, config, sky, camera, sig in src.execute("""SELECT id,original,passage,config,sky,
              camera,signature FROM views WHERE profile=? ORDER BY id""", (profile,)):
        stop()
        cohort, digest_id = pairs.execute('SELECT cohort,source FROM takes WHERE id=?', (original,)).fetchone()
        cam = json.loads(camera)
        model = cam['cameras']['cam0']
        lens = lens_from_record(cam, 0, True)
        fov = int(model['fov'])
        if (sig != digest_id or fov != model['fov'] or (lens.w, lens.h, model['fit']) != (1280, 720, 1)
                or not np.isclose(lens.f, 640./np.tan(np.radians(fov/2.)), rtol=1.e-6)):
            raise ValueError('unmatched recording or lens')
        cohorts[cohort] += 1
        db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?)', (i, profile, passage, config, cohort, sky, fov))
        samples = vectors.execute("""SELECT t_s,e,north,up,ve,vn,vu FROM targets
                               WHERE config=? AND t_s IN (4,8,12) ORDER BY t_s""", (config,)).fetchall()
        if tuple(r[0] for r in samples) != TIMES:
            raise ValueError('reference times differ')
        base = trial(src, i, 'control', 0)
        for axis, m in ARMS:
            shifted = trial(src, i, axis, m)
            for epoch, state in enumerate(samples):
                counts = compare(base[epoch], shifted[epoch])
                ref = describe(lens, np.array(state[1:]), axis, m)
                key = i, epoch, axis, m
                db.execute('INSERT INTO geometry VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (*key, *astuple(ref)))
                for factor, level in strata(ref, fov, cohort, sky):
                    db.execute('INSERT INTO bins VALUES (?,?,?,?,?,?)', (*key, factor, level))
                    bins[axis, m, factor, level].append((i, passage, ref, counts))
    if cohorts != {'original': 29, 'new': 26}:
        raise ValueError('incomplete acquisition groups')
    return bins


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.projection) as src, read(a.vectors) as vectors, read(a.pairs) as pairs:
        parent = inherit(db, src, 'report_projection_v1',
                         dict(arms=ARMS, edges=EDGES, categories=CATEGORIES, cut=CUT, times=TIMES,
                              clock='shared', numpy=np.__version__),
                         ('vectors', 'pairs', 'report_projection', 'report_projection_study', 'turn_study'))
        if parent['parent']['grid']['parent']['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py'):
            raise ValueError('different lens code')
        for profile in ('bundled', 'guarded'):
            bins = collect(db, src, vectors, pairs, profile, stop)
            for axis, m in ARMS:
                # Arm-wide extrema keep the angular sampling limits public without
                # publishing linked camera, trajectory or per-recording records.
                bounds = {}
                for field in ('range_m', 'acute_deg', 'ideal_scaled'):
                    values = [getattr(g, field) for cohort in CATEGORIES['cohort']
                              for _, _, g, _ in bins[axis, m, 'cohort', cohort]]
                    bounds['arm_min_'+field] = min(values)
                    bounds['arm_max_'+field] = max(values)
                for factor in (*EDGES, *CATEGORIES):
                    total = 0
                    for level in intervals(factor):
                        stats = summary(bins[axis, m, factor, level])
                        total += stats['scheduled']
                        rows.append(dict(profile=profile, axis=axis, shift_m=m, factor=factor, level=level,
                                         **stats, **bounds))
                    if total != 15840:
                        raise ValueError('incomplete grouping')
            db.commit()
    if (len(rows) != 720 or db.execute('SELECT count(*) FROM geometry').fetchone()[0] != 3960
            or db.execute('SELECT count(*) FROM bins').fetchone()[0] != 27720):
        raise ValueError('incomplete geometry study')


if __name__ == '__main__':
    execute(__doc__, 'projection_geometry_v1', ('projection', 'vectors', 'pairs'),
            ('projection_geometry', 'projection_geometry_study', 'report_projection',
             'report_projection_study', 'turn_study'), run)
