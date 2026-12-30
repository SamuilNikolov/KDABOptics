"""Reproduce the recorded fixed-camera observations from camera A images alone."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import zlib

import cv2

from .frozen_pairs import timestamp_stop
from .paired_models import PROFILES, fingerprint, image_signature
from .pixel_tracks import pixels
from .reserve_protocol import canonical, digest, identifier, write_once
from .tower import Recognition


def slots(a, b):
    indexes = []
    for camera in (a, b):
        values = [frame[0] for frame in camera['frames']]
        if values != sorted(set(values)) or not values or values[0] != 0 or values[-1] >= 480:
            raise ValueError('bad source index')
        indexes.append(set(values))
    return sorted(indexes[0] & indexes[1]), sorted(indexes[0]), sorted(indexes[1])


def infer(folder, profile, schedule, stop):
    """No reference detections or other images enter this function."""
    cap = json.loads((folder/'capture.json').read_bytes())
    meta = dict(edge=cap['edge'], cameras=dict(cam0=cap['cameras']['cam0']), settled=True, time_s=0.)
    tracker = Recognition(profile)
    tracker.prepare(meta)
    use = set(schedule)
    result = []
    for slot, image in pixels(folder, cap['frames']):
        if slot % 20 == 0:
            stop()
        if slot not in use:
            continue
        tracks = tracker.step(dict(meta, time_s=slot/30.), image)
        rows = [dict(track=(tracker.epochs-1)*1000000+int(r['track']), model=r['model'],
                     center_px=list(map(float, r['center_px'])), anchor_px=list(map(float, r['anchor_px'])),
                     width_px=float(r['width_px']), height_px=float(r['height_px'])) for r in tracks]
        result.append([slot, rows])
    if [v[0] for v in result] != schedule:
        raise ValueError('missing scheduled observations')
    return result


def compare(actual, expected):
    if [s for s, _ in actual] != [s for s, _ in expected]:
        raise ValueError('different replay times')
    same = added = removed = shared = labels = count = 0
    peak = 0.
    for (_, left), (_, right) in zip(actual, expected, strict=True):
        same += int(left == right)
        x, y = ({v['track']: v for v in group} for group in (left, right))
        if len(x) != len(left) or len(y) != len(right):
            raise ValueError('duplicate optical identity')
        added += len(x.keys()-y.keys())
        removed += len(y.keys()-x.keys())
        shared += len(x.keys() & y.keys())
        count += len(right)
        for key in x.keys() & y.keys():
            a, b = x[key], y[key]
            labels += int(a['model'] != b['model'])
            def values(r):
                return (*r['center_px'], *r['anchor_px'], r['width_px'], r['height_px'])
            peak = max(peak, max(abs(i-j) for i, j in zip(values(a), values(b), strict=True)))
    return dict(frames=len(actual), exact=same, archived=count, shared=shared, added=added,
                removed=removed, label_changes=labels, max_abs_px=peak)


def config(folder, current):
    meta = json.loads((folder/'manifest.json').read_bytes())
    names = sorted((p.parent.name for p in folder.glob('*/pair.json')), key=identifier)
    if meta != dict(current, order_sha256=identifier(names)):
        raise ValueError('different models, runtime, original code or recording list')
    return names, identifier(meta)


def provenance():
    # The paired manifest covers a subset of imports. Also freeze current local modules.
    folder = Path(__file__).parent
    dependencies = ('geometry', 'refine', 'shape', 'release', 'recheck', 'recordings',
                    'single_replay', 'frozen_pairs', 'wide')
    extras = {name: digest(folder/(name+'.py')) for name in dependencies}
    for name in ('optics', 'sitegeo'):
        extras[name] = digest(folder.parent/(name+'.py'))
    return dict(protocol='single_replay_v1', paired=fingerprint(), extra=extras)


def read_trace(path):
    return json.loads(zlib.decompress(path.read_bytes()))


def reproduce(a):
    if a.until.tzinfo is None or a.output.suffix:
        raise ValueError('use a new directory and a UTC deadline with offset')
    def stop():
        timestamp_stop(a)
        if (a.output/'STOP').exists():
            raise InterruptedError('stop requested')
    stop()
    cv2.setNumThreads(1)
    version = provenance()
    stamp = identifier(version)
    a.output.mkdir(exist_ok=True, parents=True)
    spec = a.output/'manifest.json'
    if spec.exists():
        if json.loads(spec.read_bytes()) != version:
            raise ValueError('cannot resume after code or model changes')
    else:
        write_once(spec, version)
    hashes = {}
    seen = set()
    for cohort, inputs, paired, expected_count in (
            ('original', a.inputs, a.original, 29), ('new', a.extra, a.new, 26)):
        names, config_hash = config(paired, version['paired'])
        if len(names) != expected_count:
            raise ValueError('incomplete acquisition cohort')
        for index, name in enumerate(names):
            stop()
            folder = inputs/name
            parent = paired/name
            info = json.loads((parent/'pair.json').read_bytes())
            key = image_signature(folder)
            if (info['input_sha256'] != key or key in seen or info['config_sha256'] != config_hash
                    or info['order'] != [PROFILES[index % 2], PROFILES[1-index % 2]]):
                raise ValueError('unmatched input pair')
            seen.add(key)
            both, left, right = slots(*(json.loads((folder/k/'capture.json').read_bytes()) for k in ('0', '1')))
            for profile in PROFILES:
                stop()
                trace = parent/profile/'motion.json'
                header = dict(version=stamp, cohort=cohort, source=key, profile=profile,
                              trace=info['outputs'][profile], right_frames=len(right))
                path = a.output/(identifier(header)+'.zlib')
                if digest(trace) != header['trace']:
                    raise ValueError('reference trace changed')
                if path.exists():
                    item = read_trace(path)
                    if item['header'] != header or item['proof'] != identifier(item['payload']):
                        raise ValueError('corrupt checkpoint')
                    stats = item['payload']['stats']
                else:
                    common = infer(folder/'0', profile, both, stop)
                    full = infer(folder/'0', profile, left, stop) if left != both else None
                    old = json.loads(trace.read_bytes())
                    stats = compare(common, [(s['slot'], s['views'][0]) for s in old['samples']])
                    payload = dict(common=common, full=full, stats=stats)
                    item = dict(header=header, payload=payload, proof=identifier(payload))
                    with path.open('xb') as stream:
                        stream.write(zlib.compress(canonical(item), 5))
                hashes[path.name] = digest(path)
                if len(hashes) % 10 == 0 or stats['exact'] != stats['frames']:
                    print('Verified', len(hashes), 'of 110 profiles. Last comparison', stats, flush=True)
            if image_signature(folder) != key:
                raise ValueError('capture changed during inference')
    stop()
    if (len(hashes) != 110 or provenance() != version
            or any(digest(a.output/name) != value for name, value in hashes.items())):
        raise ValueError('unverified outputs')
    complete = a.output/'complete.local.json'
    proof = dict(manifest=digest(spec), files=hashes)
    if complete.exists():
        if json.loads(complete.read_bytes()) != proof:
            raise ValueError('different archive')
    else:
        write_once(complete, proof)
    print('Camera A replay verified', datetime.now(timezone.utc).isoformat(), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('inputs', 'extra', 'original', 'new', 'output'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    reproduce(parser.parse_args())
