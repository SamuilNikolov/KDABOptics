"""Read the frozen repeat panel one view at a time and vary only the requested epoch."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean, stdev
from time import monotonic

import numpy as np
import psutil

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, RECEIPTS
from .projection_anchors import BITS
from .projection_encounter import code_blocks
from .projection_repeats import ARMS, NAMES, REPEATS, schedules, spread
from .projection_repeats_study import generate
from .projection_true_time_joint import STATES, ROOT
from .projection_true_time_repeats import TABLE, verify
from .report_projection import CUT, Lock, evaluate, match
from .trial_archive import meta
from .turn_study import unpack


PANEL = 1+REPEATS
DIRECTIONS = tuple(a for a, _ in ARMS)
RULES = ('estimated', 'exact')


def require(ok):
    if not ok:
        raise ValueError('inconsistent repeated timing comparison')


def direct_slots(points, age, retained):
    """Check exact requests by enumerating every possible frame within 1.5 frames."""
    target = (RECEIPTS-age)*30
    first = np.floor(target).astype(int)-1
    best = np.full(age.shape, -1, int)
    distance = np.full(age.shape, np.inf)
    require(first.min() >= 0 and first.max()+3 < len(points))
    for frame in (first, first+1, first+2, first+3):
        gap = abs(frame-target)
        ok = (retained & (target >= 60) & (frame >= 60) & (frame <= RECEIPTS*30)
              & np.isfinite(points[frame, 0]) & (gap <= 1.5) & (gap < distance))
        best[ok] = frame[ok]
        distance[ok] = gap[ok]
    return best


def direct_outcomes(camera, reports, frames, points):
    """Independent perspective division and four-receipt sums for the exact requests."""
    require(camera['height'] == 720 and camera['projection'] == camera['fit'] == 1)
    f = camera['f_px']
    result = []
    for arm in reports:
        pos = arm-camera['enu']
        depth = pos @ camera['forward']
        u = camera['cx']+f*(pos @ camera['right'])/depth
        v = camera['cy']-280-f*(pos @ camera['up'])/depth
        use = ((frames >= 0) & (depth > 0) & (u >= -.5) & (u < 1279.5) & (v >= -.5) & (v < 719.5))
        mask = np.packbits(use.reshape(-1, 3, 4), axis=2, bitorder='little')[..., 0]
        n = use.reshape(-1, 3, 4).sum(2)
        def axis_sum(x, j):
            return np.where(use, x-points[frames, j], 0.).reshape(-1, 3, 4).sum(2)
        radius = np.hypot(axis_sum(u, 0), axis_sum(v, 1))
        code = np.where(n >= 2, 1+(1000*radius >= 5*f*n), 0)
        result.append((mask, code))
    return np.stack(result).transpose(1, 0, 2, 3)


def outcomes(original, prior, row, packets, signals):
    i, _, _, raw, *state = row
    lock = Lock(*state)
    calibration = json.loads(raw)
    require(calibration['edge'] == 1280)
    lens = lens_from_record(calibration, 0, True)
    obs = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    slots = np.array([s for s, _, _ in obs], int)
    require(lock.track is not None or not len(slots))
    points = np.full((480, 2), np.nan)
    points[slots] = np.array([(x, y) for _, x, y in obs], float).reshape(-1, 2)
    result = []
    for j, (reports, estimate) in enumerate(packets):
        for k, age in enumerate((estimate, (.5, .6)[j]-signals.jitter)):
            choice, reason = match(lock, slots, age, signals.retained)
            frames = np.full(choice.shape, -1, int)
            valid = choice >= 0
            frames[valid] = slots[choice[valid]]
            anchors = np.where(valid[..., None], points[frames], np.nan)
            delta, mask = evaluate(lens, reports, anchors, reason)[:2]
            code = np.stack([code_blocks(x, y) for x, y in zip(mask, delta, strict=True)])
            if k == 0:
                record = prior.execute('SELECT slots,reason,mask,code FROM outcomes WHERE id=? AND clock=?',
                                       (i, NAMES[j])).fetchone()
                for x, blob, fmt in zip((frames, reason, mask, code), record, ('<i2','u1','u1','u1'), strict=True):
                    np.testing.assert_array_equal(x, unpack(blob, x.shape, fmt))
            else:
                check = direct_slots(points, age, signals.retained)
                np.testing.assert_array_equal(frames, check)
                expected = direct_outcomes(calibration['cameras']['cam0'], reports, check, points)
                np.testing.assert_array_equal(np.stack((mask, code)), expected)
            result.append((mask, code))
    return np.array(result).transpose(1, 0, 2, 3, 4).reshape(2, 4, 3, PANEL, -1)


def tally(mask, code):
    """Shape is timing condition, displacement, repeat (zero is original), window."""
    require(mask.shape == code.shape and mask.ndim == 4 and mask.shape[:2] == (4, 3) and mask.size)
    require(mask.dtype == code.dtype == np.uint8 and mask.max() < 16 and code.max() <= 2)
    require(np.array_equal(code > 0, BITS[mask] >= 2))
    match_reports = (mask == mask[:, :1]) & (code > 0)
    event = (code == 2) & match_reports
    event[:, 1:] &= code[:, :1] == 1
    result = {}
    common = (match_reports[:, 0].all(0) & (mask[:, 0] == mask[:1, 0]).all(0))
    quiet = common & (code[:, 0] == 1).all(0)
    for i, axis in enumerate(DIRECTIONS):
        for j in range(4):
            suffix = RULES[j%2]+'_'+NAMES[j//2]
            result[axis, 'usable_'+suffix] = match_reports[j, i].sum(-1)
            result[axis, 'event_'+suffix] = event[j, i].sum(-1)
        selected = common if i == 0 else quiet & match_reports[:, i].all(0)
        result[axis, 'matched'] = selected.sum(-1)
        warn = (code[:, i] == 2).astype(int)
        a, b, c, d = warn
        # Rows and columns both use (neither, gained, lost, both).
        state = 4*(2*a+c)+2*b+d
        for ix, x in enumerate(STATES):
            for iy, y in enumerate(STATES):
                result[axis, x+'_'+y] = (selected & (state == 4*ix+iy)).sum(-1)
        # Check eligibility from the raw memberships, then count the joint cells by packing bits.
        same = (mask[:, [0,i]] == mask[0, 0]).all(axis=(0, 1)) & (code[0, 0] > 0)
        if i:
            same &= ~(code[:, 0] == 2).any(0)
        np.testing.assert_array_equal(selected, same)
        calls = code[:, i] == 2
        for rule, before, after in [('estimated', 0, 2), ('exact', 1, 3)]:
            for field, yes in [('before', calls[before]), ('after', calls[after]),
                               ('gained', ~calls[before] & calls[after]),
                               ('lost', calls[before] & ~calls[after])]:
                result[axis, rule+'_'+field] = (same & yes).sum(-1)
            result[axis, rule+'_change'] = result[axis, rule+'_after']-result[axis, rule+'_before']
        result[axis, 'difference'] = ((a-b-c+d)*selected).sum(-1)
        np.testing.assert_array_equal(result[axis, 'difference'],
                                      result[axis, 'exact_change']-result[axis, 'estimated_change'])
        for r in range(len(same)):
            pair = calls[[0,2,1,3], r].T[same[r]]
            counts = np.bincount(np.packbits(pair, axis=1)[:, 0] >> 4, minlength=16)
            require(counts.tolist() == [result[axis, x+'_'+y][r] for x in STATES for y in STATES])
    return result


def describe(panel):
    vals = spread(panel)
    values = panel[1:].tolist()
    # Check moment calculations independently of NumPy and exclude the original.
    alt = (panel[0], mean(values), stdev(values), min(values), max(values), stdev(values)/8)
    require(all(abs(a-b) < 5.01e-9 for a, b in zip(vals.values(), alt, strict=True)))
    return dict(**vals, lower=int((panel[1:] < 0).sum()), tied=int((panel[1:] == 0).sum()),
                higher=int((panel[1:] > 0).sum()))


def contrasts(changes, sizes):
    require(changes.shape == sizes.shape == (9, PANEL) and changes.dtype.kind == 'i')
    if not (sizes > 0).all():
        raise ValueError('empty passage denominator')
    require((abs(changes) <= 2*sizes).all())
    total = changes.sum(0)
    pooled, equal = 100*total/sizes.sum(0), (100*changes/sizes).mean(0)
    for r in range(PANEL):
        pairs = list(zip(changes[:, r].tolist(), sizes[:, r].tolist()))
        require(abs(pooled[r]-100*sum(n for n, d in pairs)/sum(d for n, d in pairs)) < 1.e-10)
        require(abs(equal[r]-100*mean(n/d for n, d in pairs)) < 1.e-10)
    return dict(pooled_pp=pooled, equal_pp=equal, scheduled_pp=100*total/15840)


def summarize(groups):
    require(len(groups) == 9 and all(group.keys() == groups[0].keys() for group in groups))
    counts = {k: np.stack([g[k] for g in groups]) for k in groups[0]}
    fields = {k: v.sum(0) for k, v in counts.items()}
    for axis in DIRECTIONS:
        for name, value in contrasts(counts[axis, 'difference'], counts[axis, 'matched']).items():
            fields[axis, name] = value
    return [dict(axis=axis, measure=m, repeats=REPEATS, scheduled=15840, **describe(values))
            for (axis, m), values in fields.items()]


def panel_counts(root, count):
    """Reduce verified timing outcomes per view without retaining any new archives."""
    deadline = monotonic()+240
    def guard():
        if any((folder/'STOP').exists() for folder in (root, root.parent, root/'panel536', root/'clock12')):
            raise InterruptedError('stop requested')
        if monotonic() >= deadline or psutil.virtual_memory().available < 512*1024**2:
            raise InterruptedError('time or memory reserve')
    guard()
    paths = dict(source=root/'pixel-clock-v1.sqlite', vectors=root/'vectors-v1.sqlite',
                 projection=root/'report-projection-v1.sqlite', repeats=root/'projection-repeats-v1.sqlite')
    with (read(paths['source']) as radio, read(paths['vectors']) as vectors,
          read(paths['projection']) as original, read(paths['repeats']) as prior):
        history = meta(prior)
        require(history['study'] == 'projection_repeats_v1' and (DRAWS, REPEATS, CUT) == (96,64,5.))
        hashes = {k: digest(v) for k,v in paths.items()}
        for name in ('source', 'vectors', 'projection'):
            require(hashes[name] == history['hashes'][name])
        require(meta(original)['parent']['grid']['parent']['hashes']['optics'] == digest(ROOT.parents[1]/'optics.py'))
        for name in ('pixel_clock', 'projection_repeats', 'report_projection', 'projection_repeats_study'):
            require(history['hashes'][name] == digest(Path(__file__).with_name(name+'.py')))
        groups = []
        n = 0
        for p in range(1, 10):
            guard()
            views = original.execute("""SELECT id,passage,config,camera,track,status,top,second
                                     FROM views WHERE passage=? AND profile='guarded' ORDER BY id""",(p,)).fetchall()
            seeds, signals = schedules(p)
            require([(j, s) for j, s in enumerate(seeds)] == prior.execute(
                'SELECT replicate,seed FROM seeds WHERE passage=? ORDER BY replicate',(p,)).fetchall())
            packets = [generate(radio, vectors, p, {v[2] for v in views}, signals, name) for name in NAMES]
            np.testing.assert_array_equal(packets[0][1], packets[1][1])
            group = {}
            for row in views:
                guard()
                for key, value in count(*outcomes(original, prior, row, packets, signals)).items():
                    group[key] = group.get(key, 0)+value
            groups.append(group)
            n += len(views)
            print('Checked', n, 'of 55 views', flush=True)
        require(n == 55 and all(digest(v) == hashes[k] for k,v in paths.items()))
        guard()
        return groups


def calculate(root):
    return summarize(panel_counts(root, tally))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh aggregate CSV only')
    args = parser.parse_args()
    rows = calculate(args.archives)
    expected = [{k: str(v) for k,v in r.items()} for r in rows]
    verify(expected)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    with (args.write or TABLE).open(encoding='utf8') as f:
        require(list(csv.DictReader(f)) == expected)
    print('Verified', len(rows), 'aggregate timing summaries.')
