"""Paired crop diagnostic. Reference geometry never enters the optical replay."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .flight_inference import configuration, validate
from .images import Sweep
from .novel_motion import COUNT, FPS
from .paired_models import PROFILES
from .pixel_tracks import pixels
from .recordings import MODELS
from .refine import patch
from .report_projection import LOCK
from .reserve_protocol import digest, identifier, NETWORKS, ROOT
from .shape import blend, Shape, silhouette
from .single_replay import read_trace
from .single_schedule import choose


CROPS = ('measured', 'width', 'center', 'both')
HEADS = {'guarded': ('first', 'second', 'blend'), 'bundled': ('single',)}
N = COUNT-LOCK


def variants(box, reference):
    """The sampler takes a center and width only. Never change the source row."""
    x = np.asarray([box[:3], reference[:3]], dtype=float)
    if x.shape != (2, 3) or not np.isfinite(x).all() or x[:, 2].min() <= 0:
        raise ValueError('bad crop')
    return np.column_stack((x[[0, 0, 1, 1], :2], x[[0, 1, 0, 1], 2]))


def sample(planes, box):
    center = (np.asarray(box[:2])+.5)-.5
    return tuple(patch(p, *center, box[2]) for p in planes)


def crop_hash(planes, box):
    return hashlib.sha256(b''.join(p.tobytes() for p in sample(planes, box))).hexdigest()


def baseline(folder, meta, profile, recorded, stop):
    """Verify every optical output. Extract only the current primary vote."""
    from .tower import Recognition
    lock, rows = choose(recorded)
    if lock.status != 'used' or list(rows) != list(range(LOCK, COUNT)):
        raise ValueError('expected one complete pilot track')
    tracker = Recognition(profile)
    info = dict(edge=meta['edge'], cameras=meta['cameras'], settled=True, time_s=0.)
    tracker.prepare(info)
    engine = tracker.engine
    if engine.search.scale != 1. or engine.outline_sampling or engine.short_outline != (profile == 'guarded'):
        raise ValueError('unexpected crop policy')
    scores = np.full((N, len(MODELS)), np.nan, np.float32)
    used = np.zeros(N, bool)
    hashes = []
    for s, frame in pixels(folder, meta['frames']):
        if s % 20 == 0:
            stop()
        t = s/FPS
        detections = tracker.step(dict(info, time_s=t), frame)
        if tracker.epochs != 1 or [s, [{k: r[k] for k in ('track', 'model', 'center_px',
                'anchor_px', 'width_px', 'height_px')} for r in detections]] != recorded[s]:
            raise ValueError(f'optical replay mismatch at slot {s}')
        if s < LOCK:
            continue
        row, = [r for r in detections if r['track'] == lock.track]
        used[s-LOCK] = bool(row.get('residual_fallback'))
        queue = engine.shape.tracks.get(lock.track)
        if queue and queue[-1][0] == t:
            scores[s-LOCK] = queue[-1][1]
        planes = engine.search.sweep.short_planes() if engine.short_outline else engine.search.planes
        hashes.append(crop_hash(planes, rows[s][2:5]))
    if len(hashes) != N:
        raise ValueError('incomplete replay')
    return scores, used, np.array(hashes)


def networks(profile):
    if profile == 'bundled':
        return (Shape(),)
    if profile != 'guarded':
        raise ValueError('unknown profile')
    _, m, c, m2, c2 = (ROOT/k for k in NETWORKS)
    return Shape(m, c, 'polarity'), Shape(m2, c2, 'native')


def measure(folder, meta, profile, observed, reference, expected, hashes, stop):
    """Recreate short motion planes from pixels alone. No history or release checks."""
    heads = networks(profile)
    sweep = Sweep('basic')
    boxes = np.stack([variants(x, y) for x, y in zip(observed, reference, strict=True)])
    votes = np.full((N, len(CROPS), len(HEADS[profile]), len(MODELS)), np.nan, np.float32)
    masks = np.zeros((N, len(CROPS), len(heads), 4), np.int32)
    for s, frame in pixels(folder, meta['frames']):
        if s % 20 == 0:
            stop()
        planes = sweep.update(frame, s/FPS)
        if s < LOCK:
            continue
        i = s-LOCK
        if crop_hash(planes, boxes[i, 0]) != hashes[i]:
            raise ValueError(f'crop pixels differ at slot {s}')
        for k, box in enumerate(boxes[i]):
            crop = sample(planes, box)
            scores = []
            for h, model in enumerate(heads):
                binary, score = model.predict(*crop)
                clean = silhouette(binary)
                _, _, w, height = cv2.boundingRect(clean)
                masks[i, k, h] = binary.sum(), np.count_nonzero(clean), w, height
                if score is not None:
                    votes[i, k, h] = score
                scores.append(score)
            if len(scores) == 2:
                combined = blend(*scores, .5)
                if combined is not None:
                    votes[i, k, -1] = combined
            if k == 0 and not np.array_equal(votes[i, 0, -1], expected[i], equal_nan=True):
                raise ValueError(f'current vote differs at slot {s}')
    if not np.array_equal(np.isnan(votes[:, :, :len(heads), 0]), masks[..., 1] == 0):
        raise ValueError('mask and vote availability differ')
    return boxes, votes, masks


def tops(x):
    if x.ndim != 2 or x.shape[1] != len(MODELS):
        raise ValueError('expected five scores per observation')
    ok = ~np.isnan(x).all(axis=1)
    if (not np.isfinite(x[ok]).all() or np.any(x[ok] < 0)
            or not np.allclose(x[ok].sum(axis=1), 1., atol=1e-6, rtol=0)):
        raise ValueError('invalid score vector')
    return np.where(ok, np.array(MODELS)[x.argmax(axis=1)], 'missing')


def compare(before, after):
    if before.shape != after.shape:
        raise ValueError('unpaired scores')
    a, b = tops(before), tops(after)
    same = (a != 'missing') & (b != 'missing')
    da, jet = MODELS.index('DA42'), MODELS.index('A320neo')
    d = after[same].astype(float)-before[same].astype(float)
    change = d[:, jet]-d[:, da]
    loss = (a == 'DA42') & (b != 'DA42')
    jets = np.isin(b, ('A320neo', 'B739'))
    return dict(n=len(a), **{k: int((b == k).sum()) for k in (*MODELS, 'missing')},
                either_jet=int(jets.sum()), common=int(same.sum()),
                exit_DA42=int(loss.sum()), exit_to_jet=int((loss & jets).sum()),
                exit_missing=int((loss & (b == 'missing')).sum()),
                enter_DA42=int(((a != 'DA42') & (b == 'DA42')).sum()),
                median_margin_change=round(float(np.median(change)), 6) if len(d) else None)


def run(root, trace, stop):
    from .pilot_envelope import audit
    folder = root/'optical'
    meta = json.loads((folder/'capture.json').read_bytes())
    validate(meta)
    sealed = read_trace(trace)
    payload = sealed['payload']
    if (payload['version'] != 'flight_inference_v1' or identifier(payload) != sealed['proof']
            or payload['models'] != configuration()
            or payload['source'] != {k: digest(folder/k) for k in ('capture.json', 'frames.mjpg')}):
        raise ValueError('wrong recording, models or trace')
    verified = {p: baseline(folder, meta, p, payload['traces'][p], stop) for p in PROFILES}
    stop()
    # Only now open simulation geometry. The recognizers have gone out of scope.
    data, _ = audit(root, trace)
    data.update(crops=np.array(CROPS), classes=np.array(MODELS), model_id=identifier(payload['models']),
                score_code=digest(Path(__file__)), fps=FPS, proof=sealed['proof'],
                mask_fields=np.array(['raw_area', 'clean_area', 'clean_width', 'clean_height']))
    rows = []
    for p in PROFILES:
        vote, fallback, hashes = verified[p]
        boxes, scores, masks = measure(folder, meta, p, data[p+'_boxes'], data['reference'], vote, hashes, stop)
        for key, x in dict(vote=vote, fallback=fallback, hashes=hashes, crops=boxes,
                           scores=scores, masks=masks, heads=np.array(HEADS[p])).items():
            data[p+'_'+key] = x
        for h, head in enumerate(HEADS[p]):
            for k, name in enumerate(CROPS):
                rows.append(dict(profile=p, head=head, crop=name, baseline_fallback=int(fallback.sum()),
                                 **compare(scores[:, 0, h], scores[:, k, h])))
    if (payload['models'] != configuration() or digest(trace) != data['source_sha256'][0]
            or payload['source'] != {k: digest(folder/k) for k in ('capture.json', 'frames.mjpg')}):
        raise ValueError('inputs changed during replay')
    return data, rows


def main():
    from .anchor_comparison import write
    from .frozen_pairs import timestamp_stop
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('recording', 'trace', 'output', 'csv'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    a = parser.parse_args()
    if (a.until.tzinfo is None or a.output.exists() or a.csv.exists()
            or a.output.suffix != '.npz' or a.csv.suffix != '.csv'):
        parser.error('use a deadline with UTC offset and fresh NPZ and CSV paths')
    cv2.setNumThreads(1)
    timestamp_stop(a)
    data, rows = run(a.recording, a.trace, lambda: timestamp_stop(a))
    timestamp_stop(a)
    with a.output.open('xb') as f:
        np.savez_compressed(f, **data)
    with np.load(a.output, allow_pickle=False) as archive:
        for k, v in data.items():
            np.testing.assert_array_equal(archive[k], v)
    write(a.csv, rows)


if __name__ == '__main__':
    main()
