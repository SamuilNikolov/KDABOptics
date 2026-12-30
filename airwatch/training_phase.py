"""Audit shared circuit motion between the proposal training recipe and evaluation."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from contact import paths
from flight import Fleet, HZ
from passage_fit import envelope
from sitegeo import ROOT as PROJECT
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .recordings import MODELS, Recording, STORE, evaluation_labels
from .weather_data import MODES, ROOT, TRAIN, clips

DDL = """
CREATE TABLE samples(clip TEXT,frame INTEGER,actor TEXT,capture_s REAL,scene_s REAL,
 phase_s REAL,anchor_error_px REAL,PRIMARY KEY(clip,frame)) WITHOUT ROWID;
CREATE TABLE passages(id INTEGER PRIMARY KEY,actor TEXT,start_s REAL,period_s REAL,
 UNIQUE(actor,start_s));
CREATE TABLE configs(config TEXT PRIMARY KEY,id INTEGER REFERENCES passages,recordings INTEGER);
CREATE TABLE members(id INTEGER REFERENCES passages,clip TEXT,frame INTEGER,relative_s REAL,
 FOREIGN KEY(clip,frame) REFERENCES samples,PRIMARY KEY(id,clip,frame)) WITHOUT ROWID;
CREATE TABLE nearest(id INTEGER REFERENCES passages,tick INTEGER,t_s REAL,clip TEXT,
 frame INTEGER,gap_s REAL,FOREIGN KEY(clip,frame) REFERENCES samples,PRIMARY KEY(id,tick)) WITHOUT ROWID;
"""
TICKS = np.arange(15, 146)/10.
EPS = 1.e-9


def compare(times, start, period):
    """Same-actor cycle time. Boundaries within a nanosecond are treated as exact."""
    values = np.asarray(times, float)
    if (values.ndim != 1 or not values.size or not np.isfinite(values).all()
            or not np.isfinite([start, period]).all() or period <= 16):
        raise ValueError('invalid phase inputs')
    offset = (values-start) % period
    offset[period-offset <= EPS] = 0.
    offset[abs(offset-16.) <= EPS] = 16.
    dist = abs(TICKS[:, None]-offset)
    dist = np.minimum(dist, period-dist)
    index = dist.argmin(axis=1)
    return offset, index, dist[np.arange(len(TICKS)), index]


def recipe():
    meta = json.loads((ROOT/'Robust811'/'detector.json').read_bytes())
    folders = [folder for group in TRAIN for mode in MODES for folder in clips(group, mode)]
    names = sorted(p.relative_to(STORE).as_posix() for p in folders)
    if (meta['kind'] != 'detector' or tuple(meta['groups']) != TRAIN or tuple(meta['modes']) != MODES
            or meta['clips'] != names or len(set(names)) != 50 or meta['seed'] != 811):
        raise ValueError('different proposal training inventory')
    return meta


def sources(source, names):
    files = {'source': source, 'recipe': ROOT/'Robust811'/'detector.json',
             'proposal': ROOT/'Robust811'/'detail.onnx', 'circuits': PROJECT/'Data/circuits.json',
             'groups': PROJECT/'Data/exterior_groups.json'}
    for module in ('flight', 'optics', 'sitegeo', 'contact', 'passage_fit', 'mesh_audit'):
        files[module] = PROJECT/(module+'.py')
    for module in ('training_phase', 'weather_train', 'recordings', 'weather_data', 'frozen_pairs'):
        files[module] = Path(__file__).with_name(module+'.py')
    for actor in MODELS:
        files[actor] = PROJECT/'Data/Circuits'/(actor+'.bin')
        mesh = 'Fleet/C172P/C172P.obj' if actor == 'C172P' else paths[actor]
        files['mesh/'+actor] = PROJECT/'SourceAssets'/mesh
    for name in names:
        files[name] = ROOT/'patches'/(name+'.npz')
        for part in ('trial.json', 'film.json', 'timestamps.csv'):
            files[name+'/'+part] = STORE/name/part
    return files


def training(db, fleet, meta, stop):
    hulls = {}
    seen = Counter()
    for name in meta['clips']:
        stop()
        folder = STORE/name
        actor = json.loads((folder/'trial.json').read_bytes())['actor']
        rec = Recording(folder)
        with np.load(ROOT/'patches'/(name+'.npz'), allow_pickle=False) as patch:
            stamp, frames, params = (patch[k] for k in ('t', 'frame', 'params'))
            if (patch['source'].item() != name or patch['label'].item() != MODELS.index(actor)
                    or frames.ndim != 1 or frames.dtype.kind not in 'iu' or not len(frames)
                    or frames[0] < 0 or frames[-1] >= len(rec.serials)
                    or np.any(frames[1:] <= frames[:-1]) or params.shape != (len(frames), 8)
                    or not np.isfinite(params).all() or not np.isfinite(stamp).all()
                    or not np.array_equal(stamp, rec.times[frames])):
                raise ValueError('unmatched training frames')
        seen[(folder.parent.name, actor)] += 1
        if actor not in hulls:
            hulls[actor] = envelope(actor)
        # Reproject only the cached exposures, without decoding images or loading pixel arrays.
        rec.scene = rec.scene[frames]
        truth = evaluation_labels(rec, actor=actor, fleet=fleet.at(rec.scene), hull=hulls[actor])
        pixel = truth['center']+params[:, :2].astype(float)*params[:, 7:8]
        error = np.linalg.norm(pixel-truth['anchor'], axis=1)
        if (not truth['visible'].all() or not np.isfinite(error).all() or error.max() > .001
                or not np.array_equal(params[:, 5:7], truth['state'][:, 4:6].astype('f'))
                or not np.array_equal(params[:, 7], truth['size'][:, 0].astype('f'))):
            raise ValueError('cached labels differ from current circuit or camera')
        period = fleet.info[actor]['period']
        db.executemany('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',
                       ((name, int(i), actor, float(t), float(s), float(s % period), float(e))
                        for i, t, s, e in zip(frames, stamp, rec.scene, error, strict=True)))
    if (seen != Counter((g+'_'+m, a) for g in TRAIN for m in MODES for a in MODELS)
            or db.execute('SELECT COUNT(*) FROM samples').fetchone()[0] != meta['examples']):
        raise ValueError('incomplete training recipe')


def passages(db, src, fleet, stop):
    version = {k: json.loads(v) for k, v in src.execute('SELECT * FROM meta')}
    if (version['study'] != 'vector_study_v1'
            or any(version['hashes'][k] != digest(PROJECT/(k+'.py')) for k in ('flight', 'optics'))):
        raise ValueError('different evaluation source')
    groups = defaultdict(list)
    for config, actor, start, recordings, skies, n in src.execute("""
        SELECT config,aircraft,start_s,count(DISTINCT source),count(DISTINCT sky),count(*)
        FROM takes WHERE rig='fixed' GROUP BY config,aircraft,start_s ORDER BY config"""):
        stop()
        rows = np.asarray(list(src.execute(
            'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,))))
        if (recordings, skies, n) != (5, 5, 10):
            raise ValueError('different evaluation grid')
        np.testing.assert_allclose(rows[:, 0], TICKS, atol=EPS, rtol=0.)
        np.testing.assert_allclose(rows[:, 1:], fleet.at(start+TICKS)[actor][:, :3], atol=1.e-7, rtol=0.)
        groups[actor, start].append((config, recordings))
    if len(groups) != 9 or sum(map(len, groups.values())) != 11:
        raise ValueError('unexpected evaluation passages')
    for idx, ((actor, start), configs) in enumerate(sorted(groups.items()), 1):
        period = fleet.info[actor]['period']
        db.execute('INSERT INTO passages VALUES (?,?,?,?)', (idx, actor, start, period))
        db.executemany('INSERT INTO configs VALUES (?,?,?)', [(c, idx, n) for c, n in configs])
        samples = list(db.execute('SELECT clip,frame,scene_s FROM samples WHERE actor=? ORDER BY clip,frame',
                                  (actor,)))
        offsets, index, gap = compare([x[2] for x in samples], start, period)
        db.executemany('INSERT INTO members VALUES (?,?,?,?)',
                       ((idx, *x[:2], float(t)) for x, t in zip(samples, offsets, strict=True) if t < 16))
        db.executemany('INSERT INTO nearest VALUES (?,?,?,?,?,?)',
                       ((idx, k, float(t), *samples[index[k]][:2], float(gap[k])) for k, t in enumerate(TICKS)))


def run(db, source, meta, stop):
    fleet = Fleet()
    if meta != recipe() or any(len(fleet.tracks[a]) != HZ*fleet.info[a]['period'] for a in MODELS):
        raise ValueError('different recipe or circuit length')
    db.executescript(DDL)
    training(db, fleet, meta, stop)
    with read(source) as src:
        passages(db, src, fleet, stop)
    if meta != recipe():
        raise ValueError('changed training inventory')


def summarize(db):
    n, clips_n, error = db.execute(
        'SELECT count(*),count(DISTINCT clip),max(anchor_error_px) FROM samples').fetchone()
    for label, condition in [('all', '1'), ('overlap', 'id IN (SELECT id FROM members)'),
                             ('no_overlap', 'id NOT IN (SELECT id FROM members)')]:
        count, configs, recordings = db.execute(
            'SELECT count(DISTINCT id),count(*),coalesce(sum(recordings),0) FROM configs WHERE '+condition
        ).fetchone()
        matched, frames = db.execute(
            'SELECT count(DISTINCT clip),count(*) FROM (SELECT DISTINCT clip,frame FROM members WHERE '
            +condition+')').fetchone()
        gaps = [r[0] for r in db.execute('SELECT gap_s FROM nearest WHERE '+condition)]
        if len(gaps) != count*len(TICKS):
            raise ValueError('incomplete evaluation clock')
        yield dict(group=label, training_clips=clips_n, training_frames=n, max_label_error_px=round(error, 8),
                   passages=count, configs=configs, recordings=recordings, overlapping_clips=matched,
                   overlapping_frames=frames, ticks=len(gaps),
                   within_50ms=sum(t <= .050+EPS for t in gaps), within_100ms=sum(t <= .100+EPS for t in gaps),
                   median_gap_s=round(float(np.median(gaps)), 6) if gaps else None,
                   max_gap_s=round(max(gaps), 6) if gaps else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'output', 'csv'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    a = parser.parse_args()
    if a.csv.exists():
        parser.error('fresh CSV path required')
    meta = recipe()
    create(a, 'training_phase_v1', sources(a.source, meta['clips']),
           lambda db, stop: run(db, a.source, meta, stop))
    with read(a.output) as db:
        write(a.csv, list(summarize(db)))


if __name__ == '__main__':
    main()
