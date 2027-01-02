"""Use the simulated position epoch to request a different image on the same frozen track."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, RECEIPTS, noise
from .projection_anchors import ARMS, BITS, SHAPE
from .report_projection import CASES, CUT, FPS, MAX_GAP, Lock, evaluate, match
from .report_projection_study import packets
from .trial_archive import meta
from .turn_study import unpack


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'
CLOCKS = ('shared', 'late100')
METHODS = ('estimated', 'exact')
FILES = ('projection_true_time.csv', 'projection_true_time_age.csv')


def require(ok):
    if not ok:
        raise ValueError('inconsistent position time comparison')


def choose(lock, slots, age, kept):
    """Only optical availability, lock, report presence and timing enter selection."""
    index, reason = match(lock, slots, age, kept)
    chosen = np.full(SHAPE, -1, int)
    valid = index >= 0
    require(np.array_equal(valid, reason == 0))
    chosen[valid] = slots[index[valid]]
    require(np.all(np.abs(chosen[valid]/FPS-(RECEIPTS-age)[valid]) <= MAX_GAP+1.e-10))
    return chosen, reason


def measure(archive, clock, view):
    i, passage, camera, *state = view
    lock = Lock(*state)
    lens = lens_from_record(json.loads(camera), 0, True)
    obs = archive.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    slots = np.array([s for s, _, _ in obs], int)
    points = np.full((480, 2), np.nan)
    points[slots] = np.array([(x, y) for _, x, y in obs], float).reshape(-1, 2)
    require(lock.track is not None or not len(slots))
    jitter, = clock.execute('SELECT jitter_s FROM passages WHERE id=?', (passage,)).fetchone()
    jitter = unpack(jitter, SHAPE, '<f8')
    draws = noise(passage)
    np.testing.assert_array_equal(jitter, draws.jitter)
    acquired, membership, alarms = [], [], []
    for mode, delay in zip(CLOCKS, (.5, .6), strict=True):
        age, kept, scenarios = packets(clock, passage, mode)
        np.testing.assert_array_equal(kept, draws.retained)
        reported = scenarios[[CASES.index(arm) for arm in ARMS]]
        old = archive.execute('SELECT slots, reason FROM checks WHERE id=? AND clock=?',
                              (i, mode)).fetchone()
        for j, requested_age in enumerate((age, delay-jitter)):
            chosen, code = choose(lock, slots, requested_age, kept)
            anchors = np.where((chosen >= 0)[..., None], points[chosen], np.nan)
            delta, mask = evaluate(lens, reported, anchors, code)[:2]
            score = np.linalg.norm(delta, axis=-1)
            require(np.array_equal(np.isfinite(score), BITS[mask] >= 2))
            if j == 0:
                np.testing.assert_array_equal(chosen, unpack(old[0], SHAPE, '<i2'))
                np.testing.assert_array_equal(code, unpack(old[1], SHAPE, 'u1'))
                for k, (axis, m) in enumerate(ARMS):
                    d, b = archive.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock=?
                                            AND axis=? AND shift=?""", (i, mode, axis, m)).fetchone()
                    np.testing.assert_array_equal(delta[k], unpack(d, (DRAWS, 3, 2), '<f8'))
                    np.testing.assert_array_equal(mask[k], unpack(b, (DRAWS, 3), 'u1'))
            acquired.append(chosen.reshape(-1, 4))
            membership.append(mask.reshape(len(ARMS), -1))
            alarms.append((score >= CUT).reshape(len(ARMS), -1))
    np.testing.assert_array_equal(acquired[0], acquired[2])
    return tuple(np.stack(x) for x in (acquired, membership, alarms))


def paired(before, after, keep):
    """Count both directions, including changes hidden by equal marginal totals."""
    require(before.shape == after.shape == keep.shape and
            all(a.dtype.kind == 'b' for a in (before, after, keep)))
    return dict(n=int(keep.sum()), before=int((keep & before).sum()), after=int((keep & after).sum()),
                gain=int((keep & after & ~before).sum()), loss=int((keep & before & ~after).sum()))


def contrast(change, keep, passage):
    """Exact age effect minus estimated age effect, conditional on the same windows."""
    require(change.shape == keep.shape == passage.shape)
    if not keep.any():
        return dict(passages=0, lower=0, tied=0, higher=0, pooled_pp='', equal_pp='',
                    omit_low_pp='', omit_high_pp='')
    by_path = [change[keep & (passage == p)].mean()*100 for p in np.unique(passage[keep])]
    rates = np.asarray(by_path)
    omit = (rates.sum()-rates)/(rates.size-1) if rates.size > 1 else None
    return dict(passages=len(rates), lower=int((rates < 0).sum()), tied=int((rates == 0).sum()),
                higher=int((rates > 0).sum()), pooled_pp=round(float(change[keep].mean()*100), 6),
                equal_pp=round(float(rates.mean()), 6),
                omit_low_pp='' if omit is None else round(float(omit.min()), 6),
                omit_high_pp='' if omit is None else round(float(omit.max()), 6))


def prefix(name, values):
    return {name+'_'+k: v for k, v in values.items()}


def summary(frames, masks, warnings, passage):
    """Four conditions ordered by age and then timing rule. The last axis indexes windows."""
    require(masks.shape == warnings.shape == (4, len(ARMS), len(passage)))
    require(frames.shape == (4, len(passage), 4) and warnings.dtype.kind == 'b')
    require(masks.dtype.kind in 'iu' and np.all((0 <= masks) & (masks <= 15)))
    require(not (warnings & (BITS[masks] < 2)).any())
    available = ((frames >= 0)*[1, 2, 4, 8]).sum(axis=-1)
    require(np.all((masks & available[:, None]) == masks))
    timing_rows, age_rows = [], []
    ctrl = warnings[:, 0]
    for k, (axis, m) in enumerate(ARMS):
        use = masks[:, k]
        # A new warning needs the identical report set in its own unshifted control.
        eligible = (BITS[use] >= 2) & (use == masks[:, 0])
        event = warnings[:, k] if k == 0 else warnings[:, k] & ~ctrl
        key = dict(axis=axis, shift_m=m, scheduled=len(passage))
        for mode, a in zip(CLOCKS, (0, 2), strict=True):
            b = a+1
            x, y = eligible[a], eligible[b]
            both = x & y
            common = both & (use[a] == use[b])
            changed = ((frames[a] != frames[b])*[1, 2, 4, 8]).sum(axis=-1)
            fixed = common & ((use[a] & changed) == 0)
            require(not (fixed & (event[a] != event[b])).any())
            info = dict(clock=mode, **key, neither=int((~x & ~y).sum()),
                        estimated_only=int((x & ~y).sum()), exact_only=int((~x & y).sum()),
                        different_reports=int((both & ~common).sum()), fixed_frames=int(fixed.sum()))
            for name, j in zip(METHODS, (a, b), strict=True):
                good = eligible[j]
                info.update(prefix(name, dict(scored=int((BITS[use[j]] >= 2).sum()), eligible=int(good.sum()),
                                              warned=int(warnings[j, k].sum()), event=int((event[j] & good).sum()),
                                              outside=int((event[j] & good & ~common).sum()))))
            for rule, subset in [('common', common), ('quiet', common & ~ctrl[a] & ~ctrl[b])]:
                if rule == 'quiet' and k == 0:
                    info.update(prefix(rule, dict.fromkeys(('n', 'before', 'after', 'gain', 'loss'), '')))
                    continue
                info.update(prefix(rule, paired(event[a], event[b], subset)))
            timing_rows.append(info)
        matched = eligible.all(0) & (use == use[:1]).all(0)
        for scope in (('matched',) if k == 0 else ('matched', 'quiet')):
            keep = matched if scope == 'matched' else matched & ~ctrl.any(0)
            change = event.astype(int)
            diff = (change[3]-change[1])-(change[2]-change[0])
            age_rows.append(dict(**key, scope=scope, **contrast(diff, keep, passage),
                                 **prefix('estimated', paired(event[0], event[2], keep)),
                                 **prefix('exact', paired(event[1], event[3], keep))))
    return timing_rows, age_rows


def replay(root):
    source = root/'pixel-clock-v1.sqlite'
    with read(source) as clock, read(root/'report-projection-v1.sqlite') as archive:
        original = meta(archive)
        require(original['study'] == 'report_projection_v1' and meta(clock)['study'] == 'pixel_clock_v1')
        require(original['hashes']['source'] == digest(source))
        require(original['parent']['grid']['parent']['hashes']['optics'] == digest(ROOT.parents[1]/'optics.py'))
        views = archive.execute("""SELECT id,passage,camera,track,status,top,second FROM views
                                   WHERE profile='guarded' ORDER BY id""").fetchall()
        groups = np.repeat([v[1] for v in views], DRAWS*3)
        require(len(views) == 55 and len(np.unique(groups)) == 9)
        data = [measure(archive, clock, view) for view in views]
        frames, masks, warnings = (np.concatenate(items, axis=dim)
                                   for items, dim in zip(zip(*data, strict=True), (1, 2, 2), strict=True))
    return frames, masks, warnings, groups


def calculate(root):
    return summary(*replay(root))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='optional directory for two new aggregate files')
    args = parser.parse_args()
    tables = calculate(args.archives)
    directory = args.write or ROOT
    if args.write:
        directory.mkdir(parents=True, exist_ok=True)
        require(all(not (directory/name).exists() for name in FILES))
    for name, rows in zip(FILES, tables, strict=True):
        if args.write:
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
        with (directory/name).open(encoding='utf8') as f:
            require(list(csv.DictReader(f)) == [{k: str(v) for k, v in row.items()} for row in rows])
    print('Verified two timing rules at two ages for all 55 recordings.')
