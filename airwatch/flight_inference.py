"""Run a frozen detector on an isolated flyby aperture and save all frame outputs."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import zlib

import cv2

from .frozen_pairs import timestamp_stop
from .novel_motion import COUNT, optical_metadata
from .paired_models import PROFILES
from .reserve_protocol import canonical, digest, identifier
from .single_replay import infer, provenance


def configuration():
    package = Path(__file__).parent
    signatures = {k: digest(package/k) for k in ('mask.onnx', 'outline.onnx', 'flight_inference.py')}
    return dict(pipeline=provenance(), auxiliary=signatures)


def validate(meta):
    if (set(meta) != {'edge', 'cameras', 'frames'} or set(meta['cameras']) != {'cam0'}
            or meta['edge'] != 1280 or meta != optical_metadata(1280, meta['cameras']['cam0'], meta['frames'])
            or [r[0] for r in meta['frames']] != list(range(COUNT))
            or any(len(r) != 4 or any(type(v) is not int for v in r) for r in meta['frames'])):
        raise ValueError('only a complete isolated image stream and fixed lens are permitted')


def process(args):
    if args.until.tzinfo is None or args.output.exists() or args.output.suffix != '.zlib':
        raise ValueError('use a fresh compressed output and deadline with offset')

    def stop():
        timestamp_stop(args)

    def inputs():
        return {k: digest(args.optical/k) for k in ('capture.json', 'frames.mjpg')}

    cv2.setNumThreads(1)
    stop()
    source = inputs()
    validate(json.loads((args.optical/'capture.json').read_bytes()))
    models = configuration()
    stop()
    traces = {p: infer(args.optical, p, list(range(COUNT)), stop) for p in PROFILES}
    stop()
    if models != configuration() or source != inputs():
        raise ValueError('image source or inference configuration changed')
    payload = dict(version='flight_inference_v1', models=models, source=source, traces=traces)
    data = canonical(dict(proof=identifier(payload), payload=payload))
    with args.output.open('xb') as f:
        f.write(zlib.compress(data))
    if zlib.decompress(args.output.read_bytes()) != data:
        raise ValueError('archive verification failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('optical', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    process(parser.parse_args())
