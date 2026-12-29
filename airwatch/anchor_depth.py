"""Estimate stereo depth offsets from paired detector boxes on other flight seeds."""
from collections import Counter
from dataclasses import dataclass

import numpy as np

PENALTY = .1
HUBER = .015
CAP_M = 12.
MODEL = ('mean', 'median', 'ridge', 'huber', 'sky_mean', 'sky_huber')


@dataclass(frozen=True)
class Features:
    x: np.ndarray
    axis: np.ndarray
    meters: np.ndarray


def geometry(cameras, pixels, points):
    """Use only calibrated camera geometry, pixel anchors and box measurements."""
    n = len(points)
    if (points.shape != (n, 3) or not np.isfinite(points).all()
            or pixels.shape != (2, n, 6) or not np.isfinite(pixels).all()
            or (pixels[:, :, 4:] <= 0).any()):
        raise ValueError('invalid measurements')
    vectors = points[None, :, :]-np.asarray([cam.eye for cam in cameras])[:, None, :]
    distance = np.linalg.norm(vectors, axis=-1)
    if np.any(distance <= 0):
        raise ValueError('zero range')
    rays = vectors/distance[..., None]
    sine = np.linalg.norm(np.cross(*rays), axis=1)
    if np.any(sine < .01):
        raise ValueError('weak stereo geometry')
    axis = rays.sum(0)
    axis /= np.linalg.norm(axis, axis=1, keepdims=True)
    width = pixels[:, :, 4]
    physical = width*distance/np.array([cam.f for cam in cameras])[:, None]
    ratio = np.log(physical[0]/physical[1])
    dx, dy = ((pixels[:, :, 2:4]-pixels[:, :, :2])/width[..., None]).transpose(2, 0, 1)
    aspect = pixels[:, :, 5]/width
    x = np.column_stack((ratio, dx.T, dy.T, aspect.T, np.log(physical.mean(0)), sine))
    # Approximate range change per unit fractional-width shift in one eye.
    return Features(x, axis, np.mean(physical, 0)/sine)


@dataclass(frozen=True)
class Batch:
    take: int
    seed: str
    passage: float
    sky: str
    x: np.ndarray
    y: np.ndarray


def train(batches, exclude, sky=None):
    """Equalize seeds, passages within seed, takes within passage, then frames."""
    group = [r for r in batches if r.seed != exclude and (sky is None or sky == r.sky) and len(r.y)]
    counts = Counter((r.seed, r.passage) for r in group)
    frequency = Counter(seed for seed, _ in counts)
    if len(frequency) < 2:
        raise ValueError('insufficient other seeds')
    w = np.concatenate([np.full(len(r.y), 1./(len(frequency)*frequency[r.seed]
                          *counts[r.seed, r.passage]*len(r.y))) for r in group])
    x, y = (np.concatenate([getattr(r, k) for r in group]) for k in ('x', 'y'))
    if (not np.isclose(w.sum(), 1.) or x.shape != (len(w), 9) or y.shape != w.shape
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError('invalid calibration records')
    mean = w@x
    spread = np.sqrt(np.maximum(w@((x-mean)**2), 1.e-8))
    z = np.column_stack((np.ones(len(w)), (x-mean)/spread))
    penalty = np.diag([0.]+[PENALTY]*x.shape[1])
    def fit(weights):
        return np.linalg.solve(z.T@(weights[:, None]*z)+penalty, z.T@(weights*y))
    ridge = fit(w)
    robust = ridge
    for _ in range(8):
        residual = np.abs(y-z@robust)
        robust = fit(w*HUBER/np.maximum(HUBER, residual))
    order = np.argsort(y)
    median = y[order][np.searchsorted(np.cumsum(w[order]), .5)]
    return dict(takes=[r.take for r in group], seeds=len(frequency), frames=len(y),
                mean=float(w@y), median=float(median), center=mean.tolist(), spread=spread.tolist(),
                ridge=ridge.tolist(), huber=robust.tolist())


def adjust(points, f, model, method):
    if method not in MODEL:
        raise ValueError('unknown mapping')
    name = method.removeprefix('sky_')
    value = model[name]
    if name in ('ridge', 'huber'):
        z = (f.x-np.asarray(model['center']))/np.asarray(model['spread'])
        value = value[0]+z@np.asarray(value[1:])
    amount = np.clip(value*f.meters, -CAP_M, CAP_M)
    return points+f.axis*amount[:, None]
