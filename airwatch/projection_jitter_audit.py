"""Cross-check every exposure combination without the replay or projection functions."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sqlite3
import zlib

import numpy as np


def read(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)


def decode(blob, shape, dtype='<f8'):
    return np.frombuffer(zlib.decompress(blob), dtype=dtype).reshape(shape)


def positions(radio, passage, name):
    scenario = {'shared': 'same', 'late100': 'late100'}[name]
    ages, kept, state, heading = radio.execute("""SELECT age_s,kept,reported,unit
        FROM clocks JOIN packets USING(passage,scenario) JOIN passages ON passages.id=passage
        WHERE passage=? AND scenario=? AND arm='shared'""", (passage, scenario)).fetchone()
    age = decode(ages, (96, 12))
    np.testing.assert_allclose(age*40, np.rint(age*40), rtol=0., atol=1.e-12)
    target = np.arange(3, 15)*240-np.rint(240*age).astype(int)
    valid = decode(kept, age.shape, 'u1').astype(bool)
    loc = decode(state, (288, 4, 4))[:, :, :3]
    course = decode(heading, (288, 4, 2))
    xyz = np.repeat(loc[None], 5, axis=0)
    xyz[1, ..., :2] -= 25*course
    xyz[2, ..., :2] += 25*course
    across = course[..., ::-1]*[25., -25.]
    xyz[3, ..., :2] -= across
    xyz[4, ..., :2] += across
    return target, valid, xyz


def observations(original, i, target, kept):
    anchors = np.zeros((481, 2))
    lookup = np.full(16*240, -1, int)
    distances = np.full_like(lookup, 13)
    for slot, x, y in original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)):
        if not 60 <= slot < 480:
            raise ValueError('unexpected optical timeline')
        anchors[slot] = x, y
        # Paint each observation onto the ticks it covers. Earlier wins ties.
        for tick in range(slot*8-12, min(len(lookup), slot*8+13)):
            if abs(slot*8-tick) < distances[tick]:
                distances[tick] = abs(slot*8-tick)
                lookup[tick] = slot
    slots = np.stack([np.where(kept, lookup[target+d], -1) for d in range(-6, 7)])
    return anchors, slots.reshape(13, 288, 4)


def direct(camera, xyz, slots, anchors):
    c = camera['cameras']['cam0']
    w, h, focal = camera['edge'], c['height'], c['f_px']
    if (c['projection'], c['fit']) != (1, 1):
        raise ValueError('expected full rectangular pinhole')
    ray = xyz-np.asarray(c['enu'])
    depth = ray @ c['forward']
    x = focal*(ray @ c['right'])/depth
    y = -focal*(ray @ c['up'])/depth
    inside = (depth > 0) & (x*x+y*y <= (w*w+h*h)/4)
    x = x+c['cx']
    y = y+c['cy']-(w-h)/2
    inside &= (x >= -.5) & (y >= -.5) & (x < w-.5) & (y < h-.5)
    products = [list(product(*(set(column) for column in block.T))) for block in slots.transpose(1, 0, 2)]
    sizes = np.array(list(map(len, products)))
    indices = np.repeat(np.arange(288), sizes)
    selections = np.concatenate(products)
    selected = anchors[selections]
    count = np.tile(sizes, (5, 1))
    matched, hits = [], []
    for arm in range(5):
        usable = inside[arm, indices] & (selections >= 0)
        n = usable.sum(axis=1)
        dx = ((x[arm, indices]-selected[:, :, 0])*usable).sum(axis=1)
        dy = ((y[arm, indices]-selected[:, :, 1])*usable).sum(axis=1)
        warn = (n >= 2) & (1000*np.hypot(dx, dy) >= 5*focal*n)
        if arm == 0:
            control, baseline = usable, warn
        comparable = (n >= 2) & (usable == control).all(axis=1)
        event = (comparable & warn & ~baseline) if arm else warn
        matched.append(np.bincount(indices[comparable], minlength=288))
        hits.append(np.bincount(indices[event], minlength=288))
    return count, np.stack(matched), np.stack(hits)


def audit(args):
    with read(args.result) as result, read(args.original) as original, read(args.clock) as radio:
        identity = {k: json.loads(v) for k, v in result.execute('SELECT key,value FROM meta')}
        if identity['study'] != 'projection_jitter_v1':
            raise ValueError('wrong archive')
        for key in ('original', 'clock'):
            h = sha256()
            with getattr(args, key).open('rb') as src:
                for part in iter(lambda: src.read(1048576), b''):
                    h.update(part)
            if identity['hashes'][key] != h.hexdigest():
                raise ValueError('different inputs')
        total, groups = 0, set()
        for i, g, clock, choices, matched, hits in result.execute("""SELECT id,passage,clock,choices,
                matched,hits FROM windows JOIN views USING(id) ORDER BY id,clock"""):
            if (datetime.now(timezone.utc) >= args.until
                    or any((d/'STOP').exists() for d in [args.result.parent, *args.stop_dir])):
                raise InterruptedError('stop requested')
            camera, = original.execute('SELECT camera FROM views WHERE id=? AND passage=?', (i, g)).fetchone()
            target, kept, xyz = positions(radio, g, clock)
            points, slots = observations(original, i, target, kept)
            checks = direct(json.loads(camera), xyz, slots, points)
            for blob, values in zip((choices, matched, hits), checks, strict=True):
                np.testing.assert_array_equal(decode(blob, (5, 288), 'u1'), values)
            groups.add((i, clock))
            total += int(checks[0][0].sum())
        if len(groups) != 220:
            raise ValueError('incomplete panel')
        print('Checked', total, 'distinct selections in five arms')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('original', 'clock', 'result'):
        p.add_argument(key, type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    p.add_argument('--stop-dir', type=Path, action='append', default=[])
    audit(p.parse_args())
