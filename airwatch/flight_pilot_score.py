"""Engineering pilot only. Score sealed optical outputs against synthetic 1 Hz reports."""
import argparse
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .anchor_comparison import write
from .flight_inference import validate
from .flight_pilot_check import verify
from .novel_motion import FPS, PILOT, TIMES
from .paired_models import PROFILES
from .pixel_clock import DRAWS, RECEIPTS, SEED, noise
from .report_projection import CUT, evaluate, inject
from .reserve_protocol import digest, identifier
from .single_replay import read_trace
from .single_schedule import ARMS, associations, choose


PILOT_DRAW = 534
CLOCKS = {'nominal': (.5, .5), 'receipt': (.5, 0.), 'late100': (.6, .5)}


def simulate(position, draws, age):
    """The simulation clock stays on this side of the optical boundary."""
    epoch = RECEIPTS-age-draws.jitter
    if (position.shape != (len(TIMES), 3) or not np.isfinite(position).all()
            or epoch.min() < TIMES[0] or epoch.max() > TIMES[-1]):
        raise ValueError('incomplete trajectory')
    lo = np.floor(epoch*FPS).astype(int)
    hi = np.minimum(lo+1, len(TIMES)-1)
    movement = position[hi]-position[lo]
    actual = position[lo]+movement*(epoch*FPS-lo)[..., None]
    speed = np.linalg.norm(movement[..., :2], axis=-1, keepdims=True)*FPS
    if speed.min() < 8.:
        raise ValueError('insufficient horizontal motion')
    direction = movement[..., :2]*FPS/speed
    return epoch, actual, direction, inject(actual+draws.noise[..., :3], direction, ARMS)


def observed(points, target, actor):
    errors = [np.linalg.norm(target[i]-v[:2]) for i, v in points.items()]
    types = [r[-1] for r in points.values()]
    return dict(observed=len(points), correct=types.count(actor), withheld=types.count(None),
                wrong=sum(k is not None and k != actor for k in types),
                median_anchor_px=round(float(np.median(errors)), 5) if errors else None,
                p95_anchor_px=round(float(np.percentile(errors, 95)), 5) if errors else None)


def totals(delta, pairs):
    magnitude = np.linalg.norm(delta, axis=-1)
    support = np.isfinite(magnitude)
    flags = support & (magnitude >= CUT)
    for k, (axis, m) in enumerate(ARMS):
        common = support[k] & support[0] & (pairs[k] == pairs[0])
        yield dict(axis=axis, shift_m=m, scheduled=flags[k].size, usable=int(support[k].sum()),
                   warnings=int(flags[k].sum()), paired=int(common.sum()),
                   new=int((common & flags[k] & ~flags[0]).sum()),
                   cleared=int((common & ~flags[k] & flags[0]).sum()))


def analyze(recording, optical):
    artifact = read_trace(optical)
    payload = artifact['payload']
    if (artifact['proof'] != identifier(payload) or payload['version'] != 'flight_inference_v1'
            or set(payload['traces']) != set(PROFILES)
            or payload['source'] != {k: digest(recording/'optical'/k) for k in ('capture.json', 'frames.mjpg')}):
        raise ValueError('unmatched model outputs')
    meta = json.loads((recording/'optical/capture.json').read_bytes())
    validate(meta)
    locks = {}
    for profile, frames in payload['traces'].items():
        if [s for s, _ in frames] != [q[0] for q in meta['frames']]:
            raise ValueError('different detector exposures')
        locks[profile] = choose(frames)

    check = verify(recording)
    lens = lens_from_record(meta, 0, True)
    with (recording/'reference.local.jsonl').open() as f:
        truth = np.asarray([json.loads(r)['aircraft'][PILOT.actor]['enu'] for r in f])
    pixels, _ = lens.project(truth)
    draws = noise(PILOT_DRAW)
    archive = dict(trajectory=truth, arm_axis=np.array([k for k, _ in ARMS]),
                   arm_shift_m=np.array([m for _, m in ARMS]), seed=SEED+PILOT_DRAW,
                   kept=draws.retained, jitter_s=draws.jitter, noise=draws.noise,
                   optical_sha256=digest(optical), recording_sha256=digest(recording/'complete.local.json'),
                   analysis_sha256=digest(Path(__file__)))
    rows = []
    for name, (age, estimate) in CLOCKS.items():
        epochs, actual, direction, reports = simulate(truth, draws, age)
        archive[name+'_epochs'] = epochs
        archive[name+'_actual'] = actual
        archive[name+'_direction'] = direction
        archive[name+'_reports'] = reports
        estimated = np.full((DRAWS, len(RECEIPTS)), estimate)
        archive[name+'_estimated_age'] = estimated
        for profile in PROFILES:
            lock, points = locks[profile]
            times, code, xy = associations(lock, points, estimated, draws.retained)
            delta, mask, _, inside = evaluate(lens, reports, xy, code)
            inputs = dict(slots=times, reason=code, anchors=xy, delta=delta, masks=mask, inside=inside)
            archive.update({profile+'_'+name+'_'+k: v for k, v in inputs.items()})
            obs = observed(points, pixels, PILOT.actor)
            for summary in totals(delta, mask):
                rows.append(dict(profile=profile, clock=name, lock=lock.status, **obs, **summary))
    return check, archive, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('recording', 'optical', 'archive', 'csv'):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    if a.archive.exists() or a.csv.exists() or a.archive.suffix != '.npz' or a.csv.suffix != '.csv':
        parser.error('fresh local NPZ and aggregate CSV required')
    check, arrays, rows = analyze(a.recording, a.optical)
    with a.archive.open('xb') as f:
        np.savez_compressed(f, **arrays)
    with np.load(a.archive, allow_pickle=False) as stored:
        for k, v in arrays.items():
            np.testing.assert_array_equal(stored[k], v)
    write(a.csv, rows)
    print(json.dumps(check, allow_nan=False))


if __name__ == '__main__':
    main()
