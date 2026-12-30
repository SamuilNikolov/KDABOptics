"""Fixed-view airborne trajectories for isolated optical experiments at KDAB."""
from dataclasses import dataclass

import numpy as np


FPS = 30
COUNT = 16*FPS
TIMES = np.arange(COUNT)/FPS
MID = 8.


@dataclass(frozen=True)
class Pass:
    actor: str
    bearing_deg: float
    range_m: float
    rise_m: float
    angle_deg: float
    speed_mps: float
    climb_mps: float
    yaw_rate_dps: float
    fov_deg: float
    start_s: float
    gear: float
    rpm: float


# Engineering pilot only. Never include a pilot in the evaluation panel.
PILOT = Pass('A320neo', 253.5, 2850., 147., 34., 73.5, -2.35, .32, 18.5, 100., 1., 3600.)


def unit(degrees):
    """Horizontal direction with heading measured clockwise from north."""
    h = np.radians(degrees)
    return np.stack((np.sin(h), np.cos(h)), axis=-1)


def flight(spec, roof, times=TIMES):
    """Constant horizontal speed, vertical rate and turn rate about the midpoint."""
    t = np.asarray(times, float)-MID
    if (t.ndim != 1 or not np.isfinite(t).all() or spec.range_m <= 0 or spec.speed_mps <= 0
            or not 4. <= spec.fov_deg <= 22. or not 0. <= spec.gear <= 1.):
        raise ValueError('invalid flyby')
    center = np.asarray(roof, float)+np.r_[spec.range_m*unit(spec.bearing_deg), spec.rise_m]
    heading = spec.bearing_deg+180.+spec.angle_deg
    # The chord midpoint direction and sinc form also cover straight flight.
    rate = spec.yaw_rate_dps
    length = t*spec.speed_mps*np.sinc(rate*t/360.)
    movement = length[:, None]*unit(heading+.5*rate*t)
    position = center+np.column_stack((movement, spec.climb_mps*t))
    course = (heading+rate*t) % 360.
    velocity = np.column_stack((spec.speed_mps*unit(course), np.full_like(t, spec.climb_mps)))
    pitch = 3.+np.degrees(np.arctan2(spec.climb_mps, spec.speed_mps))
    roll = np.degrees(np.arctan(spec.speed_mps*np.radians(rate)/9.80665))
    attitude = np.column_stack((course, np.full_like(t, pitch), np.full_like(t, roll)))
    if not np.isfinite([position, velocity, attitude]).all():
        raise ValueError('nonfinite trajectory')
    return position, velocity, attitude


def point_camera(eye, points):
    """Aim once at the angular midrange of the commanded pass. No pixel feedback."""
    rays = np.asarray(points, float)-eye
    az = np.unwrap(np.arctan2(rays[:, 0], rays[:, 1]))
    mid = .5*(az.min()+az.max())
    depth = rays[:, :2] @ unit(np.degrees(mid))
    if (depth <= 0).any():
        raise ValueError('path crosses behind camera')
    el = np.arctan2(rays[:, 2], depth)
    return float(np.degrees(mid) % 360.), float(np.degrees(.5*(el.min()+el.max())))


def orientation_gap(actual, expected):
    return float(np.max(np.abs((np.asarray(actual)-np.asarray(expected)+180.) % 360.-180.)))


def matches(meta, actor, seek, pose_time, scene_time, position, attitude, gear, rpm):
    """Gate on the simulator's realized pose before retaining a camera exposure."""
    if meta.get('rejected', 0) != 0:
        raise ValueError('one or more simulation controls rejected')
    if meta.get('seek_stamp') != seek or not meta.get('settled') or not meta.get('site_settled', True):
        return False
    if (meta.get('step_hz') != FPS or meta.get('rate') != 0.
            or abs(meta['time_s']-scene_time) > 1.e-6):
        raise ValueError('unexpected simulation clock')
    if meta['poses']['applied_s'].get(actor) != pose_time:
        return False
    row = meta['aircraft'][actor]
    if row['source'] != 'override' or row['animation_source'] != 'manual':
        return False
    # The geodetic command uses a tangent frame at the aircraft rather than
    # the fixed world origin. Keep the actual ENU pose separately for scoring.
    if (not np.isfinite([*row['enu'], *row['heading_pitch_roll'], row['gear'], row['rpm']]).all()
            or np.linalg.norm(np.asarray(row['enu'])-position) > .05
            or orientation_gap(row['heading_pitch_roll'], attitude) > .12
            or abs(row['gear']-gear) > .001 or abs(row['rpm']-rpm) > .1):
        raise ValueError('unmatched aircraft pose or articulation')
    return True


def optical_metadata(edge, camera, index):
    """Construct an allowlist for image analysis. Never copy raw stream metadata."""
    keep = ('enu', 'forward', 'right', 'up', 'height', 'fov', 'projection', 'fit',
            'cx', 'cy', 'k', 'f_px')
    return dict(edge=edge, cameras={'cam0': {k: camera[k] for k in keep}}, frames=index)
