"""Specify and check the paired, trajectory-held-out KDAB viewpoint experiment."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from flight import Fleet
from optics import axes
from sitegeo import ROOT
from .flight_inference import configuration
from .flight_pilot import files, reserves
from .flight_pilot_score import CLOCKS, simulate
from .novel_motion import PILOT, TIMES, Pass, flight, point_camera, unit
from .pixel_capture import stations
from .pixel_clock import DRAWS, RECEIPTS, SEED, noise
from .recordings import MODELS
from .reserve_protocol import canonical, digest, identifier, write_once
from .single_schedule import ARMS

VERSION = 'paired_view_536_v1'
AZIMUTH = (225, 242, 253, 262, 278, 275, 260, 218, 212, 225)
START = (310, 2110, 10, 10, 10, 100, 10, 40, 70, 250)
SPEED = (32., 40., 41., 72., 74.)
RATE = (.28, .34, .36, .2, .24)
RPM = (2240., 2090., 2140., 3620., 3750.)
SEED_OFFSET = 53600
VIEWS = ('near', 'oblique')
ANGLE = (8., 39.)
SKY = 'high-noon'
FOV = 16.5
HALF = np.array([640., 360.])
ROOF = stations()[0]


def scenario(i):
    """The second site rotates about the aircraft at t=8 s, at constant range."""
    if not 0 <= i < len(AZIMUTH):
        raise ValueError('unknown flight')
    j = i % len(MODELS)
    depart = i >= len(MODELS)
    speed = SPEED[j]+(3. if depart else 0.)
    distance = 43.*speed
    az = AZIMUTH[i]
    sign = 1 if i % 4 in (0, 3) else -1
    roof_angle, other = ANGLE if i % 2 == 0 else ANGLE[::-1]
    spec = Pass(MODELS[j], az, distance, float(distance*np.tan(np.radians(3.75))),
                sign*roof_angle-180.*int(depart), speed, speed*(.048 if depart else -.042),
                RATE[j]*(1 if i % 2 else -1), FOV, START[i], float(j == 0 or not depart),
                RPM[j]+(180 if depart else 0))
    delta = distance*(unit(az)-unit(az+sign*(roof_angle-other)))
    virtual = ROOF+np.r_[delta, 0.]
    eyes = (ROOF, virtual) if i % 2 == 0 else (virtual, ROOF)
    return spec, dict(zip(VIEWS, eyes))


def schedule():
    for i in range(len(AZIMUTH)):
        for view in (VIEWS if i % 4 in (0, 3) else VIEWS[::-1]):
            yield i, view


def separation(x, y, closed=False):
    """A lower bound on separation of two polylines. Only default circuits wrap."""
    a = np.linalg.norm(np.diff(x, axis=0), axis=1).max()
    b = np.linalg.norm(np.diff(y, axis=0), axis=1).max()
    if closed:
        b = max(b, np.linalg.norm(y[0]-y[-1]))
    closest = cKDTree(y).query(x)[0].min()
    return float(max(0., closest-(a+b)/2.))


def project(x, eye, rotation):
    rays = (x-eye)@rotation.T
    f = HALF[0]/np.tan(np.radians(FOV/2))
    uv = rays[..., 1:]*np.array([1., -1.])*f/np.maximum(rays[..., :1], 1.e-6)
    return uv, rays[..., 0]


def check_geometry(i, fleet, hull, peers):
    spec, eyes = scenario(i)
    x, v, attitude = flight(spec, ROOF)
    motion = np.stack([axes(*angles) for angles in attitude])
    background = fleet.at(spec.start_s+TIMES)
    bounds = dict(circuit=separation(x, fleet.tracks[spec.actor][:, :3], True),
                  pilot=separation(x, flight(PILOT, ROOF)[0]),
                  closest_peer=min(separation(x, y) for j, y in enumerate(peers) if j != i))
    if min(bounds.values()) < 100.:
        raise ValueError('insufficient trajectory separation')
    views = {}
    for view, eye in eyes.items():
        aim = point_camera(eye, x)
        rot = axes(*aim)
        uv, z = project(x, eye, rot)
        margin = float((HALF-abs(uv)).min())
        d = x-eye
        cosine = abs((d[:, :2]*v[:, :2]).sum(1))/(np.linalg.norm(d, axis=1)*spec.speed_mps)
        angle = np.degrees(np.arccos(np.clip(cosine, 0., 1.)))
        if z.min() <= 0. or margin < 100. or not np.isfinite(uv).all():
            raise ValueError('unframed aircraft origin')
        if (view == 'near' and angle.max() > 15.) or (view == 'oblique' and angle.min() < 30.):
            raise ValueError('aspect outside planned range')
        for k, tr in background.items():
            if k != spec.actor:
                pts, depth = project(tr[:, :3], eye, rot)
                if ((depth > 0) & (abs(pts) <= HALF+75.).all(axis=1)).any():
                    raise ValueError('other aircraft near projected field')
        widths = []
        edge = np.inf
        for start in range(0, len(x), 32):
            idx = slice(start, start+32)
            corners = hull@motion[idx]+x[idx, None, :]
            pts, depth = project(corners, eye, rot)
            if depth.min() <= 0. or not np.isfinite(pts).all():
                raise ValueError('invalid projected envelope')
            edge = min(edge, float((HALF-abs(pts)).min()))
            widths.extend(np.ptp(pts[..., 0], axis=1))
        if edge < 50.:
            raise ValueError('insufficient envelope margin')
        views[view] = dict(eye=eye.tolist(), aim=aim, axis_deg=[float(angle.min()), float(angle.max())],
                           center_margin_px=margin, hull_margin_px=edge,
                           width_px=np.percentile(widths, [0, 50, 100]).tolist())
    return dict(spec=asdict(spec), bounds_m=bounds, views=views)


def signals(i):
    position = flight(scenario(i)[0], ROOF)[0]
    draws = noise(SEED_OFFSET+i)
    archive = dict(seed=SEED+SEED_OFFSET+i, receipt_s=RECEIPTS, kept=draws.retained,
                   jitter_s=draws.jitter, noise=draws.noise, trajectory=position)
    for clock, (age, estimate) in CLOCKS.items():
        t, xyz, heading, reports = simulate(position, draws, age)
        archive.update({clock+'_'+k: v for k, v in dict(epoch_s=t, xyz=xyz, direction=heading,
                        reports=reports, estimate_s=np.full(t.shape, estimate)).items()})
    return archive


def sources():
    filenames = ('airwatch/view_panel.py', 'airwatch/view_panel_capture.py',
                 'airwatch/flight_pilot_check.py', 'airwatch/flight_pilot_score.py',
                 'airwatch/pixel_clock.py', 'airwatch/report_projection.py',
                 'airwatch/single_schedule.py', 'docs/VIEW_PANEL_PLAN.md',
                 'flight.py', 'mesh_audit.py', 'passage_fit.py', 'contact.py',
                 'Data/exterior_groups.json', 'Data/circuits.json', 'Data/scene.json',
                 'Data/articulation.json', 'Data/gear.json')
    return {k: digest(ROOT/k) for k in (*filenames, *('Data/Circuits/'+m+'.bin' for m in MODELS))}


def inputs():
    return dict(protocol=VERSION, sky=SKY, captures=list(schedule()), models=configuration(),
                clocks=CLOCKS, draws=DRAWS, arms=ARMS, capture=files(), methods=sources())


def guard(root, stops, until, lead=0):
    if until.tzinfo is None or (until-datetime.now(timezone.utc)).total_seconds() <= lead:
        raise InterruptedError('deadline or insufficient time')
    if not root.resolve().is_relative_to((ROOT/'Results').resolve()):
        raise ValueError('use a private directory under Results')
    if any((path/'STOP').exists() for path in (root, root.parent, *stops)):
        raise InterruptedError('stop requested')


def freeze(root, stops, until):
    from contact import paths
    from passage_fit import envelope
    guard(root, stops, until, 60)
    reserves(launch=True)
    root.mkdir(parents=True, exist_ok=False)
    parameters = inputs()
    fleet = Fleet()
    plans = [None]*len(AZIMUTH)
    peers = [flight(scenario(i)[0], ROOF)[0] for i in range(len(plans))]
    for j, model in enumerate(MODELS):
        guard(root, stops, until, 30)
        hull = envelope(model)
        mesh = 'Fleet/C172P/C172P.obj' if model == 'C172P' else paths[model]
        for i in (j, j+len(MODELS)):
            info = check_geometry(i, fleet, hull, peers)
            info['mesh_sha256'] = digest(ROOT/'SourceAssets'/mesh)
            archive = root/f'packets{i:02d}.npz'
            arrays = signals(i)
            with archive.open('xb') as f:
                np.savez_compressed(f, **arrays)
            with np.load(archive, allow_pickle=False) as data:
                for k, v in arrays.items():
                    np.testing.assert_array_equal(data[k], v)
            plans[i] = dict(info, packets=digest(archive), seed=SEED+SEED_OFFSET+i)
    if canonical(inputs()) != canonical(parameters):
        raise ValueError('sources changed during freeze')
    guard(root, stops, until)
    content = dict(parameters=parameters, flights=plans, frozen=datetime.now(timezone.utc).isoformat())
    proof = identifier(content)
    write_once(root/'design.local.json', dict(content=content, proof=proof))
    print('Design SHA-256', proof)


def read_design(root, proof):
    stored = json.loads((root/'design.local.json').read_bytes())
    design = stored['content']
    if (stored['proof'] != proof or identifier(design) != proof
            or len(design['flights']) != len(AZIMUTH)
            or canonical(inputs()) != canonical(design['parameters'])):
        raise ValueError('design or implementation differs from freeze')
    for i, plan in enumerate(design['flights']):
        spec, eyes = scenario(i)
        if (plan['spec'] != asdict(spec) or plan['seed'] != SEED+SEED_OFFSET+i
                or any(eyes[v].tolist() != plan['views'][v]['eye'] for v in VIEWS)
                or digest(root/f'packets{i:02d}.npz') != plan['packets']):
            raise ValueError('changed geometry or report archive')
    return design


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    p.add_argument('--stop-dir', type=Path, action='append', default=[])
    return p


if __name__ == '__main__':
    args = parser().parse_args()
    freeze(args.root, args.stop_dir, args.until)
