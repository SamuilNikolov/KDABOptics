"""Render a KDAB evidence replay from archived detector and 1 Hz timing studies."""
import argparse
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .anchor_depth_study import STATUS, reports, score
from .distinct_study import read
from .frozen_pairs import timestamp_stop
from .pixel_clock import CUT, RECEIPTS, optical, windows
from .reserve_protocol import digest, identifier
from .trial_archive import meta
from .turn_study import unpack

WIDTH, HEIGHT, FPS = 1600, 900, 30
DRAW = 0
SHIFTS = (0, 25, -25)
LENGTHS = (480, 240)
BG, PANEL, LINE = '#0b131d', '#121f2c', '#2c404f'
WHITE, DIM, BLUE = '#f4f8fc', '#afc3d4', '#92bcff'
MINT, GOLD, CORAL = '#61e6c4', '#ffce79', '#ff907d'


@dataclass
class Panel:
    state: np.ndarray
    status: np.ndarray
    boxes: dict
    eye: np.ndarray
    age: float
    codes: np.ndarray
    offsets: np.ndarray
    means: np.ndarray


def offsets(state, radio, draw):
    """Change the injected offset only between disjoint scoring windows."""
    age, kept, packets, direction = radio
    image, codes = optical(state, age, kept)
    delta = packets - image
    delta[:, :, :2] += direction * np.repeat(SHIFTS, 4)[None, :, None]
    means = windows(delta, codes == 0).reshape(-1, 3, 4)
    # Verify that the three independent original arms give exactly these calls.
    result = score(state, radio)
    for j, key in enumerate(('false', 'forward', 'backward')):
        valid = result['available'].reshape(-1, 3)[:, j]
        calls = result[key].reshape(-1, 3)[:, j].copy()
        if j:
            calls |= result[key+'_reverse'].reshape(-1, 3)[:, j]
        norms = np.linalg.norm(means[:, j, :2], axis=1)
        if not np.array_equal(valid, np.isfinite(norms)) or not np.array_equal(calls, norms >= CUT):
            raise ValueError('different scoring windows')
    if not np.isfinite(age[draw]).all() or np.ptp(age[draw]) != 0:
        raise ValueError('expected one transferred clock')
    return age[draw, 0], codes[draw], delta[draw, :, :2], means[draw, :, :2]


def phase(slot, rain=False):
    """Count only reports whose receipt times have passed."""
    if not 0 <= slot < 480:
        raise ValueError('invalid slot')
    count = int(np.searchsorted(RECEIPTS*FPS, slot, side='right'))
    if rain:
        return 0, min(4, count)
    j = min(max(0, (count-1)//4), 2)
    return j, count-4*j


def state_now(panel, slot):
    k = (slot-45)//3
    if k < 0:
        return None, 'Acquiring stereo track'
    if k >= len(panel.state):
        return None, 'End of measurement interval'
    if panel.status[k] != 0:
        return None, 'Waiting for stereo lock' if panel.status[k] in (1, 2) else 'No stereo estimate'
    return panel.state[k], 'Optical estimate'


def source(args, chapter):
    sky = ('high-noon', 'cold-front')[chapter]
    with (read(args.depth) as db, read(args.grid) as grid,
          read(args.source) as clock, read(args.moving) as moving):
        record = meta(db)
        if (record['study'] != 'anchor_depth_v1' or record['settings']['codes'] != list(STATUS)
                or any(record['hashes'][k] != digest(getattr(args, k)) for k in ('source', 'grid', 'moving'))):
            raise ValueError('different study')
        (row,) = grid.execute("""SELECT id,original_id,cohort,source,first_slot FROM takes
            WHERE config='raised' AND sky=? AND aircraft='A320neo' AND rig='moving'
            AND profile='guarded'""", (sky,)).fetchall()
        i, origin, cohort, sha, lock = row
        base = (args.original if cohort == 'original' else args.new)/f'raised_{sky}_1'
        sig = identifier([[digest(base/eye/k) for k in ('capture.json', 'frames.mjpg')]
                          for eye in ('0', '1')])
        if sig != sha or not (base/'complete').is_file():
            raise ValueError('different imagery')
        data = json.loads((base/'0/capture.json').read_bytes())
        eye = np.asarray(data['cameras']['cam0']['enu'])
        passage, = clock.execute('SELECT passage FROM takes WHERE id=? AND source=?', (i, sha)).fetchone()
        radio = reports(clock, passage, 'same')
        state, reason = db.execute("""SELECT state,reason FROM trials
                                 WHERE id=? AND method='sky_huber'""", (i,)).fetchone()
        state, reason = unpack(state, (131, 6), '<f8'), unpack(reason, (131,), 'u1')
        if not np.array_equal(np.isfinite(state).all(1), reason == 0):
            raise ValueError('inconsistent support mask')
        boxes = {s: box for s, *box in moving.execute("""SELECT slot,cx,cy,width,height
                 FROM measurements WHERE id=? AND eye=0 AND slot>=?""", (origin, lock))}
        panel = Panel(state, reason, boxes, eye, *offsets(state, radio, DRAW))
    return base/'0/frames.mjpg', data['frames'], panel


@lru_cache(None)
def font(size, bold):
    for name in (('segoeuib.ttf', 'DejaVuSans-Bold.ttf') if bold else ('segoeui.ttf', 'DejaVuSans.ttf')):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise ValueError('a sans serif font is required')


def label(draw, x, y, text, size=21, color=WHITE, bold=False, anchor='lm'):
    draw.text((x, y), text, font=font(size, bold), fill=color, anchor=anchor)


def view(page, draw, bgr, slot, panel):
    # A fixed, time-only editorial pan. No simulator positions enter the crop.
    left = 91 + 1.08*slot
    top = 237
    matrix = np.array([[2., 0., -2*left], [0., 2., -2*top]])
    crop = cv2.warpAffine(bgr, matrix, (1040, 430), flags=cv2.INTER_LINEAR)
    page.paste(Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)), (42, 118))
    if slot in panel.boxes:
        cx, cy, w, h = panel.boxes[slot]
        for a in (-1, 1):
            for b in (-1, 1):
                x = round(42 + 2*(cx-left) + a*(w+21))
                y = round(118 + 2*(cy-top) + b*(h+23))
                corner = [(x-23*a, y), (x, y), (x, y-17*b)]
                draw.line(corner, '#182a32', 6)
                draw.line(corner, MINT, 3)
    draw.rounded_rectangle((62, 138, 318, 178), 5, fill=BG)
    label(draw, 78, 157, 'CAMERA A    /    2× CROP', 17, WHITE, True)
    draw.rounded_rectangle((922, 138, 1062, 178), 5, fill=BG)
    label(draw, 992, 157, f'T + {slot/FPS:05.2f} s', 18, WHITE, True, 'mm')
    state, desc = state_now(panel, slot)
    draw.rectangle((42, 548, 1081, 627), PANEL)
    color = MINT if state is not None else GOLD
    draw.ellipse((65, 580, 77, 592), color)
    label(draw, 93, 586, desc, 22, color, True)
    distance = f'{np.linalg.norm(state[:3]-panel.eye):,.0f} m' if state is not None else '—'
    speed = f'{np.linalg.norm(state[3:5]):.1f} m/s' if state is not None else '—'
    for x, name, value in ((426, 'Slant range', distance), (732, 'Ground speed', speed)):
        draw.line((x-24, 568, x-24, 608), LINE, 2)
        label(draw, x, 586, name, 19, DIM)
        label(draw, x+269 if x < 700 else 1058, 586, value, 24, WHITE, True, 'rm')


def plot(draw, panel, j, count):
    draw.rectangle((1106, 118, 1557, 627), PANEL)
    label(draw, 1131, 151, 'ADS-B minus camera', 26, WHITE, True)
    label(draw, 1131, 185, 'Horizontal offset   /   north up', 19, DIM)
    cx, cy, scale = 1332, 380, 4.15
    for r in (20, 40):
        d = round(scale*r)
        draw.ellipse((cx-d, cy-d, cx+d, cy+d), outline=GOLD if r == CUT else LINE, width=2)
    draw.line((cx-173, cy, cx+173, cy), LINE, 1)
    draw.line((cx, cy-167, cx, cy+167), LINE, 1)
    label(draw, cx+11, cy-153, 'N', 16, DIM, True)
    label(draw, cx+151, cy+15, 'E', 16, DIM, True)
    label(draw, cx-130, cy-32, '20 m', 17, GOLD, True)
    draw.ellipse((cx-6, cy-6, cx+6, cy+6), MINT)
    points = panel.offsets[4*j:4*j+count]
    for e, n in points:
        if np.isfinite(e):
            x, y = round(cx+scale*e), round(cy-scale*n)
            if np.hypot(x-cx, y-cy) > 166:
                raise ValueError('point out of plot')
            draw.line((x-5, y-5, x+5, y+5), BLUE, 3)
            draw.line((x-5, y+5, x+5, y-5), BLUE, 3)
    if count == 4 and np.isfinite(panel.means[j]).all():
        e, n = panel.means[j]
        x, y = round(cx+scale*e), round(cy-scale*n)
        col = CORAL if np.hypot(e, n) >= CUT else WHITE
        draw.line((cx, cy, x, y), col, 2)
        draw.ellipse((x-10, y-10, x+10, y+10), outline=col, width=4)
    for x, color, word in ((1132, MINT, 'Camera'), (1270, BLUE, 'Report'), (1408, WHITE, 'Mean')):
        if color == BLUE:
            draw.line((x, 582, x+12, 594), color, 3)
            draw.line((x, 594, x+12, 582), color, 3)
        elif color == MINT:
            draw.ellipse((x, 582, x+12, 594), color)
        else:
            draw.ellipse((x, 581, x+14, 595), outline=color, width=3)
        label(draw, x+23, 588, word, 18, DIM)


def outcome(panel, j):
    distance = np.linalg.norm(panel.means[j])
    if not np.isfinite(distance):
        return 'Withheld', 'Too few pairs', GOLD
    alarm = distance >= CUT
    status = ('False alert' if alarm else 'Below limit') if j == 0 else ('Flagged' if alarm else 'Missed')
    color = CORAL if alarm else GOLD if j else MINT
    return f'{distance:.1f} m', status, color


def timeline(draw, chapter, panel, active, count):
    segments = ('No shift', '25 m ahead', '25 m behind')
    for j in range(1 if chapter else 3):
        x = 42+j*512
        done = 4 if j < active else count if j == active else 0
        selected = active == j
        draw.line((x, 657, x+491, 657), BLUE if selected else LINE, 3)
        label(draw, x, 691, f'0{j+1}    {segments[j]}', 23, WHITE if j <= active else DIM, True)
        usable = 0
        for k in range(4):
            u = x+376+k*30
            if k >= done:
                draw.ellipse((u, 682, u+16, 698), outline=LINE, width=2)
            elif panel.codes[4*j+k]:
                draw.line((u+1, 683, u+15, 697), GOLD, 3)
                draw.line((u+1, 697, u+15, 683), GOLD, 3)
            else:
                draw.ellipse((u, 682, u+16, 698), BLUE)
                usable += 1
        if done == 4:
            value, word, color = outcome(panel, j)
        elif selected:
            value, word, color = f'{usable} / 4', 'Usable pairs', BLUE
        else:
            value, word, color = '—', 'Pending', DIM
        label(draw, x, 751, value, 41, color, True)
        label(draw, x+490, 752, word, 24, color, True, 'rm')
    if chapter:
        draw.line((554, 657, 1557, 657), LINE, 3)
        label(draw, 570, 694, 'Same approach, same radio reports', 26, WHITE, True)
        message = ('Camera B loses the original track. One pair is too little to decide.'
                   if count == 4 else 'At least two of the four reports need a matching stereo position.')
        label(draw, 570, 748, message, 23, GOLD if count == 4 else DIM)


def compose(chapter, slot, panel, frame):
    page = Image.new('RGB', (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(page)
    label(draw, 42, 32, 'KDAB     /     DIGITAL TWIN                                   SIMULATED REPLAY', 18, MINT, True)
    title = 'A320neo in rain   /   Tracking loss' if chapter else 'A320neo arrival   /   Three position tests'
    label(draw, 42, 77, title, 36, WHITE, True)
    label(draw, 1558, 33, 'STEREO   10 Hz      /      ADS-B   1 Hz', 18, DIM, True, 'rm')
    label(draw, 1558, 77, f'Estimated report age   {1000*panel.age:.0f} ms', 23, WHITE, True, 'rm')
    view(page, draw, frame, slot, panel)
    j, count = phase(slot, bool(chapter))
    plot(draw, panel, j, count)
    timeline(draw, chapter, panel, j, count)
    draw.line((42, 803, 1557, 803), LINE, 2)
    label(draw, 42, 844, 'Alert when the mean horizontal offset reaches 20 m.', 22, WHITE, True)
    label(draw, 1558, 844, 'Four reports per test     /     ×  Missing pair     /     Known lighting', 20, DIM, False, 'rm')
    progress = (sum(LENGTHS[:chapter])+slot+1)/sum(LENGTHS)
    draw.rectangle((0, 895, int(progress*WIDTH)-1, 899), MINT)
    return page


def frames(args):
    for chapter, total in enumerate(LENGTHS):
        timestamp_stop(args)
        path, index, panel = source(args, chapter)
        print('Pass', chapter+1, [outcome(panel, j)[:2] for j in range(1 if chapter else 3)], flush=True)
        with path.open('rb') as f:
            for s in range(total):
                if s % 15 == 0:
                    timestamp_stop(args)
                if args.preview and s not in ((30, 105, 321, 433) if not chapter else (116, 214)):
                    continue
                number, offset, n, _ = index[s]
                if number != s:
                    raise ValueError('image time mismatch')
                f.seek(offset)
                frame = cv2.imdecode(np.frombuffer(f.read(n), np.uint8), cv2.IMREAD_COLOR)
                if frame.shape != (720, 1280, 3):
                    raise ValueError('camera dimensions changed')
                yield chapter, s, compose(chapter, s, panel, frame)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ('depth', 'source', 'grid', 'moving', 'original', 'new', 'output'):
        p.add_argument(k, type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    p.add_argument('--stop-dir', type=Path, action='append', default=[])
    p.add_argument('--preview', action='store_true')
    a = p.parse_args()
    if a.until.tzinfo is None or a.output.exists() or a.output.suffix != '.mp4':
        p.error('fresh local MP4 and timezone-aware deadline required')
    cv2.setNumThreads(1)
    if a.preview:
        for chapter, slot, page in frames(a):
            dest = a.output.with_name(f'{a.output.stem}-{chapter}-{slot}.jpg')
            with dest.open('xb') as f:
                page.save(f, format='JPEG', quality=94)
        return
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        output = Path(tmp)/'replay.mp4'
        with subprocess.Popen(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo',
                '-pix_fmt', 'rgb24', '-s', f'{WIDTH}x{HEIGHT}', '-r', str(FPS), '-i', 'pipe:0',
                '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-threads', '2',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output)], stdin=subprocess.PIPE) as proc:
            for _, _, page in frames(a):
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError('encoding failed')
        timestamp_stop(a)
        if a.output.exists():
            raise FileExistsError(a.output)
        output.rename(a.output)


if __name__ == '__main__':
    main()
