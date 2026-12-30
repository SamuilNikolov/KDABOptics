"""Identify the limits of trajectory separation in the local optical replay archives."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path

from .anchor_comparison import write
from .distinct_study import read
from .frozen_pairs import create
from .recordings import MODELS, STORE
from .trial_archive import meta


DDL = """
CREATE TABLE files(name TEXT PRIMARY KEY,bytes INTEGER,sha256 TEXT);
CREATE TABLE candidates(name TEXT PRIMARY KEY,actor TEXT,stage TEXT,
 start_s REAL,exposures INTEGER,held INTEGER,offgrid INTEGER,default_phase_count INTEGER);
CREATE TABLE matched(name TEXT REFERENCES candidates,clip TEXT,frame INTEGER,relative_s REAL,
 PRIMARY KEY(name,clip,frame)) WITHOUT ROWID;
"""
EXCLUSIONS = ('missing_media', 'training', 'missing_request', 'unknown_actor', 'offline_unverified',
              'different_camera', 'invalid_timeline', 'off_grid', 'too_few', 'trajectory_unverified')


def inventory():
    return sorted(Path(base) for base, _, names in os.walk(STORE)
                  if set(names) & {'trial.json', 'film.json', 'Live.mp4'})


def timing(serials, table):
    """Use only the first 16 scene seconds. A held output frame is not an exposure."""
    lookup = {}
    for item in table:
        serial = float(item['serial'])
        scene = float(item['scene_s'])
        if not serial.is_integer() or serial in lookup or not math.isfinite(scene):
            raise ValueError('invalid exposure index')
        lookup[int(serial)] = scene
    if not serials or any(k not in lookup for k in serials):
        raise ValueError('missing serials')
    times = [lookup[k] for k in serials]
    if any(b < a or (y != x and b == a) for x, y, a, b in zip(serials, serials[1:], times, times[1:])):
        raise ValueError('non-increasing exposure time')
    start = times[0]
    slots = set()
    off = held = 0
    last = None
    for s, t in zip(serials, times, strict=True):
        # Decimal capture stamps have 10 ns resolution. Exclude the exact right
        # boundary even if binary addition places it a fraction of a ns later.
        if t-start >= 16.-1.e-10:
            break
        if s == last:
            held += 1
            continue
        last = s
        dt = (t-start)*30
        slot = round(dt)
        if abs(dt-slot) > .001 or slot >= 480 or slot in slots:
            off += 1
        else:
            slots.add(slot)
    if 0 not in slots:
        raise ValueError('missing opening frame')
    stage = 'off_grid' if off else 'too_few' if len(slots) < 432 else 'trajectory_unverified'
    return stage, start, len(slots), held, off


def camera(trial, film):
    spec = trial.get('lenses', {}).get('cam0', {})
    return (film.get('camera_indices') == [0] and trial.get('edge') == 1280
            and spec.get('height') == 720 and spec.get('projection') == 1
            and 0. < spec.get('fov', 0.) <= 22.)


def review(folder, training, read_file):
    name = folder.relative_to(STORE).as_posix()
    media = folder/'Live.mp4'
    if (not media.is_file() or not media.stat().st_size
            or not all((folder/k).is_file() for k in ('trial.json', 'film.json', 'timestamps.csv'))):
        return None, 'missing_media'
    read_file(media, size_only=True)
    trial = json.loads(read_file(folder/'trial.json'))
    actor = trial.get('actor')
    if name in training:
        return actor, 'training'
    request_path = folder.parent/'request.json'
    if not request_path.is_file():
        return actor, 'missing_request'
    if actor not in MODELS:
        return actor, 'unknown_actor'
    request = json.loads(read_file(request_path))
    if request.get('offline') is not True:
        return actor, 'offline_unverified'
    film = json.loads(read_file(folder/'film.json'))
    if not camera(trial, film):
        return actor, 'different_camera'
    fields = set(trial) | set(film) | set(request)
    if any(term in field.lower() for field in fields for term in ('trajectory', 'state_history', 'circuit')):
        raise ValueError('review additional trajectory evidence before excluding a candidate')
    lines = io.StringIO(read_file(folder/'timestamps.csv').decode('utf-8-sig'))
    try:
        return actor, *timing(film['serials'], csv.DictReader(lines))
    except (ValueError, KeyError, TypeError):
        return actor, 'invalid_timeline'


def run(a, db, stop):
    db.executescript(DDL)
    with read(a.training) as train, read(a.projection) as primary:
        if meta(train)['study'] != 'training_phase_v1' or meta(primary)['study'] != 'report_projection_v1':
            raise ValueError('different source studies')
        samples = defaultdict(list)
        names = set()
        for actor, clip, frame, scene in train.execute('SELECT actor,clip,frame,scene_s FROM samples'):
            samples[actor].append((clip, frame, scene))
            names.add(clip)
        periods = dict(train.execute('SELECT DISTINCT actor,period_s FROM passages'))
        groups = dict(primary.execute("""SELECT config,count(DISTINCT signature)
                                          FROM views GROUP BY config"""))
        checked = dict(train.execute("""SELECT config,recordings FROM configs
                                        WHERE id IN (SELECT id FROM members)"""))
        if groups != checked or len(groups) != 11:
            raise ValueError('grid differs from verified overlap groups')
        ngrid = sum(groups.values())
        if ngrid != 55 or len(names) != 50 or set(periods) != set(MODELS):
            raise ValueError('unmatched proposal cache or grid')
    visited = {}

    def record(path, size_only=False):
        name = path.relative_to(STORE).as_posix()
        data = None if size_only else path.read_bytes()
        value = (path.stat().st_size, None if size_only else hashlib.sha256(data).hexdigest())
        if value != visited.setdefault(name, value):
            raise ValueError('changed shared metadata')
        return data

    totals = Counter()
    folders = inventory()
    for j, folder in enumerate(folders):
        if j % 10 == 0:
            stop()
        name = folder.relative_to(STORE).as_posix()
        actor, stage, *timing_data = review(folder, names, record)
        totals[stage] += 1
        start, exposures, held, offgrid = timing_data or (None,)*4
        matches = []
        if start is not None:
            for clip, frame, scene in samples[actor]:
                phase = (scene-start) % periods[actor]
                if phase < 16.:
                    matches.append((name, clip, frame, phase))
        db.execute('INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?)',
                   (name, actor, stage, start, exposures, held, offgrid,
                    len(matches) if start is not None else None))
        db.executemany('INSERT INTO matched VALUES (?,?,?,?)', matches)
    db.executemany('INSERT INTO files VALUES (?,?,?)', [(k, *v) for k, v in visited.items()])
    if (totals['training'] != len(names) or set(totals)-set(EXCLUSIONS) or folders != inventory()):
        raise ValueError('changed archive membership')
    db.execute('INSERT INTO meta VALUES (?,?)', ('grid_recordings', json.dumps(ngrid)))


def summary(db):
    n = db.execute('SELECT count(*) FROM candidates').fetchone()[0]
    for stage in EXCLUSIONS:
        count, known, overlap = db.execute("""SELECT count(*),count(start_s),
             coalesce(sum(default_phase_count>0),0) FROM candidates WHERE stage=?""", (stage,)).fetchone()
        yield dict(collection='trials', inventory=n, exclusion=stage, recordings=count,
                   times_checked=known, conditional_phase_overlap=overlap)
    grid = meta(db)['grid_recordings']
    yield dict(collection='paired_grid', inventory=grid, exclusion='development', recordings=grid,
               times_checked=grid, conditional_phase_overlap=grid)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('training', 'projection', 'output', 'csv'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    a = parser.parse_args()
    if a.csv.exists() or a.csv.suffix != '.csv':
        parser.error('fresh CSV path required')
    hashes = {'training': a.training, 'projection': a.projection, 'inventory': Path(__file__)}
    create(a, 'trajectory_split_v1', hashes, lambda db, stop: run(a, db, stop))
    with read(a.output) as db:
        write(a.csv, list(summary(db)))


if __name__ == '__main__':
    main()
