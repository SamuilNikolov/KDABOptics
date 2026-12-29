"""Score local ENU positions and motion. The trajectory tangent is distinct from body attitude."""
import numpy as np

FIELDS = ('position_m','horizontal_m','vertical_m','along_m','cross_m','velocity_mps',
          'ground_speed_mps','speed3_mps','climb_mps','track_deg','slope_deg')
MIN_GROUND_SPEED = 8.


def errors(estimate, truth, axis):
    """Return per-epoch differences, retaining all failed optical fits as NaNs."""
    if (estimate.shape != truth.shape or estimate.ndim != 3 or estimate.shape[1:] != (2,3)
            or axis.shape != (3,) or not np.isclose(axis @ axis,1.,atol=1.e-8,rtol=0.)
            or abs(axis[2]) > 1.e-9 or not np.isfinite(truth).all()
            or np.isinf(estimate).any()):
        raise ValueError('invalid ENU inputs')
    valid = np.isfinite(estimate).all((1,2))
    if np.any(np.isfinite(estimate).any((1,2)) != valid):
        raise ValueError('partial state')
    def norm(x):
        return np.linalg.norm(x,axis=1)
    diff = estimate - truth
    p, v = diff[:,0], diff[:,1]
    u, w = estimate[:,1], truth[:,1]
    speed, target = norm(u[:,:2]), norm(w[:,:2])
    # Clockwise from true north. Signed shortest difference in [-180,180).
    az = np.arctan2(u[:,0],u[:,1]) - np.arctan2(w[:,0],w[:,1])
    track = (np.degrees(az)+180.) % 360. - 180.
    slope = np.degrees(np.arctan2(u[:,2],speed) - np.arctan2(w[:,2],target))
    usable = (target >= MIN_GROUND_SPEED) & (speed >= MIN_GROUND_SPEED)
    right = np.array([axis[1],-axis[0],0.])
    return np.column_stack((norm(p), norm(p[:,:2]), p[:,2], p@axis, p@right, norm(v),
                            speed-target, norm(u)-norm(w), v[:,2],
                            np.where(usable,track,np.nan), np.where(usable,slope,np.nan)))


def common(x):
    """All methods must support the query. A speed guard applies to angular metrics only."""
    if x.ndim != 3 or x.shape[2] != len(FIELDS) or np.isinf(x).any():
        raise ValueError('misaligned metric arrays')
    position=np.isfinite(x[:,:,0]).all(0)
    angle=np.isfinite(x[:,:,-1]).all(0)
    if (np.any(angle & ~position) or
        not np.array_equal(np.isfinite(x[:,:,-1]),np.isfinite(x[:,:,-2]))):
        raise ValueError('angular support mismatch')
    return position,angle
