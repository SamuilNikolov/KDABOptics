"""Tag frozen image decisions by the simulated reference geometry, for analysis only."""
from bisect import bisect_right
from dataclasses import dataclass

import numpy as np

from .report_projection import CUT

TIMES = (4., 8., 12.)
ARMS = tuple((axis, m) for axis in ('along', 'right') for m in (-100, -60, -25, 25, 60, 100))
EDGES = dict(ideal_scaled=(2.5, 5, 10, 20), acute_deg=(5, 15, 30, 60),
             range_m=(1000, 2000, 3000), px_per_m=(5, 10, 15))
CATEGORIES = dict(fov=('5', '6', '7', '8', '9'), cohort=('original', 'new'),
                  sky=('high-noon', 'backlight', 'cold-front', 'three-decks', 'sunset'))


@dataclass(frozen=True)
class Reference:
    range_m: float
    depth_m: float
    px_per_m: float
    acute_deg: float
    ideal_px: float
    ideal_scaled: float
    inside: int
    shifted_inside: int


def describe(lens, state, axis, shift):
    """Project two noiseless points even if one lies outside the active sensor."""
    if (lens.model != 1 or lens.f <= 0 or state.shape != (6,) or not np.isfinite(state).all()
            or (axis, shift) not in ARMS or np.linalg.norm(state[3:5]) < 8.):
        raise ValueError('incompatible reference')
    course = state[3:5]/np.linalg.norm(state[3:5])
    if axis == 'right':
        course = np.array([course[1], -course[0]])
    direction = np.append(course, 0.)
    xyz = np.stack((state[:3], state[:3]+shift*direction))
    depth = (xyz-lens.eye) @ lens.R[0]
    if not np.isfinite(depth).all() or depth.min() <= 0.:
        raise ValueError('reference behind camera')
    delta = xyz[0]-lens.eye
    slant = np.linalg.norm(delta)
    angle = np.degrees(np.arccos(np.clip(abs(delta @ direction)/slant, 0., 1.)))
    uv, inside = lens.project(xyz)
    pixels = np.linalg.norm(uv[1]-uv[0])
    geom = (slant, depth[0], lens.f/depth[0], angle, pixels, pixels*1000./lens.f)
    if not np.isfinite(geom).all():
        raise ValueError('invalid reference projection')
    return Reference(*map(float, geom), *map(int, inside))


def intervals(name):
    if name in CATEGORIES:
        return CATEGORIES[name]
    edges = (0, *EDGES[name], 'inf')
    return tuple(f'[{a},{b})' for a, b in zip(edges, edges[1:]))


def strata(ref, fov, cohort, sky):
    for name, edges in EDGES.items():
        yield name, intervals(name)[bisect_right(edges, getattr(ref, name))]
    for name, value in (('fov', str(fov)), ('cohort', cohort), ('sky', sky)):
        if value not in CATEGORIES[name]:
            raise ValueError('unknown recording condition')
        yield name, value


def compare(control, shifted):
    x, mask = control
    y, other = shifted
    if (x.ndim != 1 or any(v.shape != x.shape for v in (mask, y, other))
            or np.isinf(x).any() or np.isinf(y).any()):
        raise ValueError('different window samples')
    for scores, bits in (control, shifted):
        if (bits.dtype.kind != 'u' or (bits > 15).any()
                or not np.array_equal(np.isfinite(scores), np.array([i.bit_count() >= 2 for i in range(16)])[bits])):
            raise ValueError('mask and window support differ')
    base, use = np.isfinite(x), np.isfinite(y)
    same = base & use & (mask == other)
    prev, warn = x >= CUT, y >= CUT
    fields = dict(nominal=base, usable=use, false_warnings=prev, warnings=warn, paired=same,
                  quiet_pairs=same & ~prev, gained=same & warn & ~prev, cleared=same & prev & ~warn,
                  lost=base & ~use, recovered=~base & use, changed=base & use & ~same)
    return dict(scheduled=len(x), **{name: int(v.sum()) for name, v in fields.items()})


def summary(block):
    """A block contains recording-window pairs with 96 report draws each."""
    counts = {name: 0 for name in ('scheduled', 'nominal', 'usable', 'false_warnings', 'warnings', 'paired',
                                   'quiet_pairs', 'gained', 'cleared', 'lost', 'recovered', 'changed')}
    for _, _, _, values in block:
        for name in counts:
            counts[name] += values[name]
    n = len({p for _, p, _, _ in block})
    common = len({p for _, p, _, values in block if values['paired']})
    def rate(denominator):
        return counts['gained']/denominator if denominator else None
    return dict(recordings=len({i for i, _, _, _ in block}), passages=n, paired_passages=common,
                sparse=int(n < 3), paired_sparse=int(common < 3), reference_windows=len(block),
                nominal_outside=sum(1-g.inside for _, _, g, _ in block),
                shifted_outside=sum(1-g.shifted_inside for _, _, g, _ in block),
                median_ideal_px=float(np.median([g.ideal_px for _, _, g, _ in block])) if block else None,
                **counts, new_per_scheduled=rate(counts['scheduled']), new_per_quiet_pair=rate(counts['quiet_pairs']))
