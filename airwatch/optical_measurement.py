"""Check detector graphs and selection against a completed private camera replay."""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from .infer import DEFAULT, WORK
from .paired_models import PROFILES
from .report_projection import select
from .reserve_protocol import NETWORKS, ROOT, digest, identifier
from .single_replay import provenance, read_trace
from .single_schedule import choose


def graph(path, guarded):
    """Read the recorded detector without loading the training framework."""
    model = cv2.dnn.readNetFromONNX(np.fromfile(path, dtype='u1'))
    layers = [model.getLayer(k) for k in model.getLayerNames()]
    shapes = [layer.blobs[0].shape for layer in layers if layer.type == 'Convolution']
    if shapes != [(12, 2, 3, 3), (18, 12, 3, 3), (24, 18, 3, 3), (36, 24, 3, 3)]:
        raise ValueError('unexpected convolutional layers')
    x = np.random.default_rng(42).normal(size=(8, 2, 56, 96)).astype('f')
    model.setInput(x)
    scores = model.forward()
    if (scores.shape != (8, 15) or not np.isfinite(scores).all()
            or np.ptp(scores[:, 1]) == 0
            or bool(np.all(np.ptp(scores[:, 1:6], axis=1) == 0)) != guarded):
        raise ValueError('unexpected proposal output')


def count(frames):
    """Erase type calls after detection and before the existing selection routine."""
    if any(not 0 <= t < 480 for t, _ in frames):
        raise ValueError('invalid slot')
    lock, rows = choose(frames)
    stripped = [(t, [dict(r, model=None) for r in objects]) for t, objects in frames]
    new, points = choose(stripped)
    ids = {t: [dict(track=r['track']) for r in objects] for t, objects in frames}
    if lock != new or lock != select(ids) or {t: (*r[:-1], None) for t, r in rows.items()} != points:
        raise ValueError('selection or geometry changed after removing type calls')
    return Counter(recordings=1, common=len(frames), shared=sum(len(v) for _, v in frames),
                   common_locks=int(lock.track is not None), common_points=len(rows))


def audit(folder):
    manifest = folder/'manifest.json'
    proof = json.loads((folder/'complete.local.json').read_bytes())
    version = provenance()
    if proof['manifest'] != digest(manifest) or version != json.loads(manifest.read_bytes()):
        raise ValueError('replay configuration differs')
    graph(DEFAULT if DEFAULT.exists() else WORK/'detail.onnx', False)
    graph(ROOT/NETWORKS[0], True)
    stamp = identifier(version)
    totals = {key: Counter() for key in PROFILES}
    seen = {key: set() for key in PROFILES}
    for path in sorted(folder.glob('*.zlib')):
        if (folder/'STOP').exists() or (folder.parent/'STOP').exists():
            raise InterruptedError('stop requested')
        if digest(path) != proof['files'].pop(path.name, None):
            raise ValueError('unexpected replay checkpoint')
        item = read_trace(path)
        h = item['header']
        profile = h['profile']
        if (path.stem != identifier(h) or h['version'] != stamp or profile not in PROFILES
                or h['source'] in seen[profile] or item['proof'] != identifier(item['payload'])):
            raise ValueError('invalid or duplicate checkpoint')
        seen[profile].add(h['source'])
        totals[profile].update(count(item['payload']['common']))
    if proof['files'] or len(seen['guarded']) != 55 or seen['guarded'] != seen['bundled']:
        raise ValueError('missing or unmatched camera replays')
    evidence = Path(__file__).resolve().parents[1]/'docs/metrics/single_replay.csv'
    with evidence.open(encoding='utf8') as stream:
        rows = list(csv.DictReader(stream))
    if sorted(r['profile'] for r in rows) != sorted(PROFILES):
        raise ValueError('different published profiles')
    for r in rows:
        if any(int(r[k]) != n for k, n in totals[r['profile']].items()):
            raise ValueError('selection totals differ from published camera replay')
    return {k: dict(v) for k, v in totals.items()}


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    cv2.setNumThreads(1)
    print(json.dumps(audit(parser.parse_args().folder), sort_keys=True))
