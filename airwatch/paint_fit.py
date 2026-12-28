"""Single-camera measurements for a straight runway pass. SI units unless noted.

No flight reports or UTC timestamps enter the optical fit. Image positions
must have the same scale on both axes. Projected motion is toward image left
and the near wheel is to the left of the far wheel in this rear-quarter view.
"""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class PaintFit:
    speed: float
    contact_station: float
    stations: np.ndarray
    px_per_m: np.ndarray
    residual_rms: float

    def station(self, relative_seconds):
        return self.contact_station + self.speed * np.asarray(relative_seconds)


def fit_paint(t, nose, near, far, corner, marker_station, *,
              wheelbase, track, lateral, cross_time=None):
    """t relative to contact. Positive station points down the runway.

    Use the projected wheelbase and main axle as a local two-axis ruler.
    Optional cross_time is camera lateral distance divided by speed in
    seconds. It adds a small finite-range correction using a horizontal
    pinhole, fixed aircraft yaw along the runway and locally centered aim.
    """
    t, nose, near, far, corner, marker_station = [
        np.asarray(v, dtype=float) for v in (t,nose,near,far,corner,marker_station)]
    if (t.ndim != 1 or t.size < 3 or np.ptp(t) <= 0 or
            any(v.shape != t.shape or not np.isfinite(v).all()
                for v in (t,nose,near,far,corner,marker_station))):
        raise ValueError('need at least three finite, aligned samples spanning time')
    if (not np.all(nose < near) or not np.all(near < far) or
        not np.isfinite([wheelbase,track,lateral]).all() or min(wheelbase,track) <= 0
        or (cross_time is not None and not 0 < cross_time < np.inf)):
        raise ValueError('invalid dimensions or unsupported view')
    a = ((near+far)*.5-nose)/wheelbase
    d = (far-near)/track
    speed = None
    for _ in range(1 if cross_time is None else 6):
        # u = center - (a*x + d*y)/(1 + p*x - q*y)
        # x forward from the main gear, y toward camera.
        if speed is None:
            p = q = 0.
        else:
            r = speed*cross_time*np.hypot(a,d)/a
            p = d/np.hypot(a,d)/r
            q = a/np.hypot(a,d)/r
        center = (near*(1-q*track/2)+far*(1+q*track/2))/2
        a = (center-nose)*(1+p*wheelbase)/wheelbase
        d = (center-near)*(1-q*track/2)/(track/2)
        delta = center-corner
        if np.any(a-p*delta <= 0):
            raise ValueError('singular paint projection')
        x = (delta*(1-q*lateral)-d*lateral)/(a-p*delta)
        stations = marker_station-x
        speed, intercept = np.polyfit(t,stations,1)
        if not np.isfinite(speed) or speed <= 0:
            raise ValueError('non-forward station fit')
    err = stations-(speed*t+intercept)
    return PaintFit(float(speed),float(intercept),stations,np.hypot(a,d),
                    float(np.sqrt(np.mean(err**2))))


def relative_clearance(edge_y, tire_y, px_per_m, contact_index):
    """Short-window vertical ruler. Zero is a visually selected contact.

    Assumes the apparent vertical separation of the runway reference and
    wheel path is constant in metres. Do not extrapolate outside this window.
    """
    edge_y,tire_y,scale = map(np.asarray,(edge_y,tire_y,px_per_m))
    if (edge_y.ndim!=1 or edge_y.shape!=tire_y.shape or scale.shape!=edge_y.shape
        or not np.isfinite([edge_y,tire_y,scale]).all() or np.any(scale<=0)):
        raise ValueError('check vertical landmarks and image scale')
    dy = (edge_y-tire_y)/scale
    return dy-dy[contact_index]


def clock_from_station(fit, report_seconds, report_station):
    """Implied contact time, consuming this report as calibration evidence."""
    return report_seconds+(fit.contact_station-report_station)/fit.speed


def timing_residual(fit, report_seconds, report_station, assumed_contact):
    """Optical minus archived station. Clock uncertainty is shared across rows."""
    return fit.station(np.asarray(report_seconds)-assumed_contact)-report_station


def glide_height(seconds_to_contact, speed, degrees=3., flare=4.):
    """Conditional constant slope and quadratic flare, not an observation."""
    if not (0 < degrees < 90 and 0 < speed < np.inf and 0 < flare < np.inf):
        raise ValueError('invalid approach scenario')
    sec = np.maximum(0.,seconds_to_contact)
    return speed*np.tan(np.deg2rad(degrees))*np.where(
        sec < flare, sec*sec/(2*flare), sec-flare/2)
