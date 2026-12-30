"""Audit recorded pose and file identities before allowing an offline pilot replay."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from flight import Fleet
from optics import lens_from_record
from .flight_pilot import valid_camera
from .novel_motion import FPS, PILOT, TIMES, flight, optical_metadata, orientation_gap, point_camera
from .pixel_capture import stations
from .reserve_protocol import digest


def separation(position, circuit):
    """Lower bound for all points on the two piecewise linear paths."""
    closest = float(cKDTree(circuit).query(position)[0].min())
    a = np.linalg.norm(np.diff(position, axis=0), axis=1).max()
    b = np.linalg.norm(np.roll(circuit, -1, axis=0)-circuit, axis=1).max()
    return closest, float(max(0., closest-(a+b)/2.))


def stream(tape, index):
    if len(index) != len(TIMES):
        raise ValueError('incomplete interval')
    previous = -1
    with tape.open('rb') as f:
        for i, (slot, offset, length, serial) in enumerate(index):
            if (i != slot or serial <= previous or offset != f.tell() or length < 4):
                raise ValueError('invalid exposure index')
            data = f.read(length)
            if len(data) != length or not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
                raise ValueError('invalid JPEG limits')
            previous = serial
        if f.read(1):
            raise ValueError('unindexed image data')


def verify(root, spec=PILOT):
    proof = json.loads((root/'complete.local.json').read_bytes())
    files = ('request.local.json', 'scene.local.json', 'reference.local.jsonl',
             'optical/capture.json', 'optical/frames.mjpg')
    if proof != {k: digest(root/k) for k in files}:
        raise ValueError('changed recording')
    recorded = json.loads((root/'request.local.json').read_bytes())
    if recorded['spec'] != asdict(spec):
        raise ValueError('flight differs from plan')
    meta = json.loads((root/'optical/capture.json').read_bytes())
    scene = json.loads((root/'scene.local.json').read_bytes())
    index = meta['frames']
    if meta != optical_metadata(1280, scene['camera'], index):
        raise ValueError('unexpected optical metadata')
    stream(root/'optical/frames.mjpg', index)
    planned, velocity, attitude = flight(spec, stations()[0])
    heading, pitch = point_camera(recorded['eye'], planned)
    if not valid_camera(dict(meta, active_sensors=1, settled=True), recorded['eye'], heading, pitch, spec.fov_deg):
        raise ValueError('different camera')
    lens = lens_from_record(meta, 0, True)
    with (root/'reference.local.jsonl').open() as f:
        data = [json.loads(line) for line in f]
    if len(data) != len(TIMES):
        raise ValueError('missing references')
    for key in ('serial', 'frame', 'time_s', 'captured', 'seek', 'pose_time'):
        seq = np.asarray([r[key] for r in data])
        if not np.isfinite(seq).all() or not (np.diff(seq) > 0).all():
            raise ValueError('invalid reference order')
    observed = []
    rotations = []
    for i, r in enumerate(data):
        actual = r['aircraft'][spec.actor]
        if (r['slot'] != i or r['serial'] != index[i][3]
                or abs(r['time_s']-spec.start_s-i/FPS) > 1.e-6
                or r['pose_time'] != r['poses']['applied_s'][spec.actor]
                or r['pose_time'] != r['seek']+1 or actual['source'] != 'override'
                or actual['animation_source'] != 'manual'
                or abs(actual['gear']-spec.gear) > .001 or abs(actual['rpm']-spec.rpm) > .1):
            raise ValueError('reference mismatch')
        observed.append(actual['enu'])
        rotations.append(actual['heading_pitch_roll'])
    position = np.asarray(observed)
    error = np.linalg.norm(position-planned, axis=1)
    angle = orientation_gap(rotations, attitude)
    if not np.isfinite(error).all() or not error.max() <= .05 or not angle <= .12:
        raise ValueError('pose mismatch')
    xy, inside = lens.project(position)
    if not inside.all():
        raise ValueError('target leaves image')
    margin = np.minimum(xy+.5, [lens.w-.5, lens.h-.5]-xy)
    fleet = Fleet()
    closest, lower = separation(position, fleet.tracks[spec.actor][:, :3])
    others = 0
    for other in data[0]['aircraft']:
        if other != spec.actor:
            pts = [r['aircraft'][other]['enu'] for r in data]
            others += int(lens.project(pts)[1].sum())
    los = position-lens.eye
    direction = velocity.copy()
    direction[:, 2] = 0.
    cosine = abs((direction*los).sum(axis=1))/(np.linalg.norm(los, axis=1)*spec.speed_mps)
    bearing = np.degrees(np.arccos(np.clip(cosine, 0., 1.)))
    return dict(frames=len(data), max_position_error_m=float(error.max()), max_angle_error_deg=angle,
                center_min_margin_px=float(margin.min()), other_origins_inside=others,
                closest_sample_m=closest, circuit_lower_m=lower, min_axis_deg=float(bearing.min()),
                max_axis_deg=float(bearing.max()), elapsed_capture_s=scene['duration_s'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path)
    print(json.dumps(verify(parser.parse_args().recording), indent=2, allow_nan=False))
