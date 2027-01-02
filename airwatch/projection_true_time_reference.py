"""Recheck each time choice and warning from original packets and measured points."""
from argparse import ArgumentParser
from bisect import bisect_left
from contextlib import closing
import json
from math import fsum, hypot
from pathlib import Path
import sqlite3
import struct
import zlib

from .projection_true_time import ARMS, measure, require


def decode(blob, fmt):
    return list(struct.iter_unpack('<'+fmt, zlib.decompress(blob)))


def nearest(slots, second, query, scale):
    """Compare exact integer distances to adjacent available frames at a given receipt."""
    if not slots or query < 2*scale or query > second*scale:
        return -1
    j = bisect_left(slots, (query*30+scale-1)//scale)
    candidates = [(abs(frame*scale-30*query), frame) for frame in slots[max(0, j-1):j+1]
                  if 60 <= frame <= second*30]
    if not candidates:
        return -1
    distance, winner = min(candidates)
    return winner if 2*distance <= 3*scale else -1


def reference_times(slots, second, estimated, jitter, extra):
    # Estimated delays are multiples of 25 ms. Preserve the stored jitter exactly.
    tick = round(40*estimated)
    require(abs(40*estimated-tick) < 1.e-10)
    num, den = jitter.as_integer_ratio()
    epoch = (10*second-5-extra)*den+10*num
    return (nearest(slots, second, 40*second-tick, 40),
            nearest(slots, second, epoch, 10*den))


def project(camera, point, unit, axis, distance):
    """Direct perspective division for the rectilinear camera and center crop."""
    east, north, up, _ = point
    dx, dy = unit
    if axis == 'right':
        dx, dy = dy, -dx
    x, y, z = camera['enu']
    delta = (east+distance*dx-x, north+distance*dy-y, up-z)
    depth, right, vertical = (fsum(a*b for a, b in zip(delta, camera[key], strict=True))
                              for key in ('forward', 'right', 'up'))
    if depth <= 0:
        return None
    u = camera['cx']+camera['f_px']*right/depth
    v = camera['cy']-280-camera['f_px']*vertical/depth
    if -.5 <= u < 1279.5 and -.5 <= v < 719.5:
        return u, v
    return None


def verify_view(archive, clock, view):
    i, passage, cam = view[:3]
    calibration = json.loads(cam)
    camera = calibration['cameras']['cam0']
    require((calibration['edge'], camera['height'], camera['projection'], camera['fit']) == (1280,720,1,1))
    observed = {s: (x, y) for s, x, y in archive.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,))}
    slots = sorted(observed)
    values = clock.execute('SELECT common_s,jitter_s,kept FROM passages WHERE id=?', (passage,)).fetchone()
    estimates, jitter, keep = (decode(b, fmt) for b, fmt in zip(values, ('d', 'd', 'B'), strict=True))
    frames, masks, alarms = measure(archive, clock, view)
    checks = 0
    for extra, scenario in enumerate(('same', 'late100')):
        raw, head = clock.execute('SELECT reported,unit FROM packets WHERE passage=? AND scenario=?',
                                  (passage, scenario)).fetchone()
        positions, headings = decode(raw, '4d'), decode(head, '2d')
        for w in range(288):
            ids = range(w*4, w*4+4)
            choices = [reference_times(slots, 3+p%12, estimates[p//12][0], jitter[p][0], extra)
                       if keep[p][0] else (-1, -1) for p in ids]
            for mode, selected in enumerate(zip(*choices, strict=True)):
                index = 2*extra + mode
                require(tuple(frames[index, w]) == selected)
                for k, (axis, m) in enumerate(ARMS):
                    bits, x, y = 0, [], []
                    for j, (p, slot) in enumerate(zip(ids, selected, strict=True)):
                        if slot < 0:
                            continue
                        uv = project(camera, positions[p], headings[p], axis, m)
                        if uv is not None:
                            bits |= 1 << j
                            x.append(uv[0]-observed[slot][0])
                            y.append(uv[1]-observed[slot][1])
                    yes = len(x) >= 2 and 1000*hypot(fsum(x), fsum(y)) >= 5*camera['f_px']*len(x)
                    require(masks[index, k, w] == bits and alarms[index, k, w] == yes)
                    checks += 1
    return checks


def verify(root):
    def open_db(name):
        uri = (root/(name+'-v1.sqlite')).resolve().as_uri()+'?mode=ro'
        return closing(sqlite3.connect(uri, uri=True))
    with open_db('pixel-clock') as clock, open_db('report-projection') as archive:
        views = archive.execute("""SELECT id,passage,camera,track,status,top,second FROM views
                                   WHERE profile='guarded' ORDER BY id""")
        n = sum(verify_view(archive, clock, row) for row in views)
        require(n == 55*96*3*2*2*5)
        return n


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    print(f'Checked {verify(parser.parse_args().archives):,} masks and decisions including missing windows.')
