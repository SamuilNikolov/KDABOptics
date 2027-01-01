"""Determine which lateral sign opposes added age without using warning outcomes."""
import numpy as np

from .view_geometry import RECEIPTS, SEED_OFFSET, geometry, interpolate, noise


def aspect(ray, course):
    """Return +1 for right and -1 for left opposed by delay, and signed radial motion."""
    if (ray.shape != course.shape or ray.shape[-1] != 2 or not ray.size
            or not np.isfinite(ray).all() or not np.isfinite(course).all()):
        raise ValueError('expected finite horizontal rays and courses')
    dot = (ray*course).sum(axis=-1)
    sine = ray[..., 1]*course[..., 0]-ray[..., 0]*course[..., 1]
    scale = np.linalg.norm(ray, axis=-1)*np.linalg.norm(course, axis=-1)
    if np.any(np.minimum(abs(dot), abs(sine)) <= 1.e-10*scale):
        raise ValueError('ambiguous radial direction or alignment')
    radial = np.sign(dot).astype(int)
    return radial*np.sign(sine).astype(int), radial


def labels(index):
    """Check midpoint labels against the actual 100 ms position changes in each view."""
    path, lenses = geometry(index)
    midpoint, course = interpolate(path, np.array(8.))
    draws = noise(SEED_OFFSET+index)
    t = RECEIPTS-.5-draws.jitter
    current, u = interpolate(path, t)
    older, v = interpolate(path, t-.1)
    optical, _ = interpolate(path, RECEIPTS-.5)
    labels = []
    for lens in lenses:
        sign, radial = aspect(midpoint[:2]-lens.eye[:2], course)
        ray = np.broadcast_to(optical[..., :2]-lens.eye[:2], u.shape)
        for heading in (u, v):
            which, direction = aspect(ray, heading)
            if np.any(which != sign) or np.any(direction != radial):
                raise ValueError('aspect changes within a path')
        # Project the secant displacement onto the oriented right normal of the ray.
        normal = radial*np.stack((ray[..., 1], -ray[..., 0]), axis=-1)
        actual = ((older-current)[..., :2]*normal).sum(axis=-1)
        if not (actual*sign < 0).all():
            raise ValueError('finite displacement contradicts midpoint label')
        labels.append((int(sign), int(radial)))
    return tuple(labels)
