"""Reproject independently surveyed check points with the same pose used for aircraft."""
from collections import Counter
from fractions import Fraction
from math import hypot

from .rooftop_manifest import fields, integer, label, require
from .rooftop_projection import dot, vector


PIXEL_TOLERANCE = Fraction(1, 100_000_000)
METRICS = ('recordings', 'missing_geometry', 'held_points', 'checked', 'outside', 'unmeasured',
           'over_budget')


def register(document, segments):
    fields(document, 'version recordings')
    records = document['recordings']
    require(integer(document['version']) == 1 and type(records) is dict and
            records.keys() == {s['recording'] for s in segments})
    return records


def review(record, geometry, view):
    """Verify signed vectors and budget classifications, never refit the supplied pose."""
    counts = Counter(dict.fromkeys(METRICS, 0))
    counts['recordings'] = 1
    if view is None:
        require(record is None and geometry is None)
        counts['missing_geometry'] = 1
        return counts
    fields(record, 'fit_enu_m held')
    fit, held = record['fit_enu_m'], record['held']
    require(type(fit) is dict and fit.keys() == set(geometry['fit']) and type(held) is dict)
    require(not fit.keys() & held.keys())
    seen = {vector(xyz, 3) for xyz in fit.values()}
    require(len(seen) == len(fit) and view.center not in seen)
    projected = {}
    for key, point in held.items():
        fields(point, 'enu_m before_px after_px')
        xyz = vector(point['enu_m'], 3)
        require(xyz not in seen and xyz != view.center)
        seen.add(xyz)
        projected[label(key)] = view.project(xyz)
    counts['held_points'] = len(held)
    zones = {}
    for phase in ('before', 'after'):
        points = geometry[phase]
        require(len(points) == len(held) and {p['key'] for p in points} == held.keys())
        observations = set()
        for item in points:
            key = item['key']
            require(zones.setdefault(key, item['zone']) == item['zone'])
            xy = held[key][phase+'_px']
            if xy is not None:
                xy = vector(xy, 2)
                require(view.inside(xy) and xy not in observations)
                observations.add(xy)
            declared = item['residual_px']
            uv = projected[key]
            if uv is None or xy is None:
                require(declared is None)
                counts['outside' if uv is None else 'unmeasured'] += 1
                continue
            residual = tuple(u-x for u, x in zip(uv, xy, strict=True))
            stored = vector(declared, 2)
            require(all(abs(a-b) <= PIXEL_TOLERANCE for a, b in zip(residual, stored, strict=True)))
            exceeds = dot(residual, residual)*1_000_000 > view.focal**2
            # A small rounding allowance must never change the manifest's decision.
            require(exceeds == (1000*hypot(*declared) > geometry['focal_px']))
            counts['checked'] += 1
            counts['over_budget'] += exceeds
    require(counts['checked']+counts['outside']+counts['unmeasured'] == 2*len(held))
    return counts
