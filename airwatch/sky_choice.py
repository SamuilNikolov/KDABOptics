"""Single-image lighting choices. Inputs are reduced sky pixels, with no sensor metadata."""
from dataclasses import dataclass

import numpy as np

SKIES = ('backlight', 'cold-front', 'high-noon', 'sunset', 'three-decks')
# Multipliers in decoded RGB values, after JPEG reduction.
GAINS = {'original': (1., 1., 1.), 'dim': (.8, .8, .8), 'bright': (1.2, 1.2, 1.2),
         'warm': (1.1, 1., .9), 'cool': (.9, 1., 1.1)}
RULES = ('nearest', 'centroid', 'chroma', 'mixture')
EPS = 1.e-6


def descriptor(image, gain):
    """Use the median RGB of the upper quarter only. Do not inspect the runway."""
    if image.shape != (90, 160, 3) or image.dtype != np.uint8:
        raise ValueError('expected a 1/8 resolution 720p BGR image')
    rgb = image[:22, :, ::-1]/255.
    return np.median(np.clip(rgb*np.asarray(GAINS[gain]), 0., 1.), axis=(0, 1))


@dataclass
class Record:
    i: int
    seed: str
    sky: str
    x: np.ndarray


def chroma(x):
    return x/np.maximum(x.sum(-1, keepdims=True), EPS)


def templates(samples, holdout):
    """Average takes within each sky and training seed. Exclude every take of the target seed."""
    group = [r for r in samples if r.seed != holdout]
    seeds = sorted({r.seed for r in group})
    if len(seeds) != 4 or len(set(r.i for r in group)) != len(group):
        raise ValueError('incomplete or duplicate training examples')
    training = {}
    for sky in SKIES:
        for seed in seeds:
            rows = [r for r in group if (r.sky, r.seed) == (sky, seed)]
            if not rows:
                raise ValueError('missing training sky')
            training[sky, seed] = np.mean([r.x for r in rows], axis=0)
    bank = np.array([[training[sky, s] for s in seeds] for sky in SKIES])
    if bank.shape != (len(SKIES), 4, 3) or not np.isfinite(bank).all() or np.any((bank < 0) | (bank > 1)):
        raise ValueError('invalid template bank')
    return bank, sorted(r.i for r in group)


def choose(x, bank):
    if x.shape != (3,) or not np.isfinite(x).all() or np.any((x < 0) | (x > 1)):
        raise ValueError('invalid color descriptor')
    nearest = np.sum((bank-x)**2, axis=2).min(1)
    centroid = np.sum((bank.mean(1)-x)**2, axis=1)
    color = np.sum((chroma(bank).mean(1)-chroma(x))**2, axis=1)
    weights = 1./(EPS+centroid)
    unit = np.eye(len(SKIES))
    return dict(nearest=unit[nearest.argmin()], centroid=unit[centroid.argmin()],
                chroma=unit[color.argmin()], mixture=weights/weights.sum())
