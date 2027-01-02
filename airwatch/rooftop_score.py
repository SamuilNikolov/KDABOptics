"""Verify Eq. (4) from fixed optical observations and two sets of rectified report projections."""
from collections import Counter
from fractions import Fraction
from math import isclose, sqrt

from .rooftop_manifest import fields, integer, label, number, require
from .rooftop_schedule import SECOND, distinct, select


ARMS = ('control', 'forward')
METRICS = ('control_pairs', 'forward_pairs', 'shared_pairs', 'control_scores', 'forward_scores')


def pixel(xy):
    require(type(xy) is list and len(xy) == 2)
    return tuple(Fraction(str(number(x))) for x in xy)


def squared(pairs, focal_px):
    """Keep the threshold comparison exact for the decimal representation of parsed inputs."""
    f = focal_px if isinstance(focal_px, Fraction) else Fraction(str(number(focal_px)))
    require(f > 0 and 2 <= len(pairs) <= 4)
    dx, dy = [sum(projected[k]-anchor[k] for projected, anchor in pairs) for k in (0, 1)]
    return (dx*dx + dy*dy) * (1000/(len(pairs)*f))**2


def check_score(result, pairs, focal_px):
    """The presence of a projected point fixes membership, including singletons."""
    mask = sum(1 << bit for bit in pairs)
    require(integer(result['mask']) == mask)
    if len(pairs) < 2:
        require(result['score'] is None)
        return False
    score = number(result['score'])
    value = squared(list(pairs.values()), focal_px)
    require(score >= 0 and (score >= 5) == (value >= 25))
    require(isclose(score, sqrt(value), rel_tol=1e-12, abs_tol=1e-9))
    return True


def audit(row, entry, reports, receipt_error, geometry, choices, *, derived=None, direction=None,
          observe_window=None):
    """Call after validating every declared recording index and mask against the frozen track."""
    coords = row['anchors_px']
    frames = row['track_frames']
    projections = row['projections_px'] if derived is None else derived
    require(type(coords) is list and len(coords) == len(frames))
    require(type(projections) is list and len(projections) == 12)
    anchors = {i: pixel(xy) for i, xy in zip(frames, coords, strict=True)}
    focal = geometry['focal_px'] if geometry is not None else None
    updates = distinct(reports)
    counts = Counter()
    require(direction is None or derived is not None)
    arms = ARMS if direction is None else (*ARMS, 'right')
    for w, (window, (_, expected, _)) in enumerate(zip(row['windows'], choices, strict=True)):
        pairs = {arm: {} for arm in arms}
        for bit, frame in enumerate(expected):
            slot = 4*w+bit
            supplied = projections[slot]
            if frame is None:
                require(supplied is None)
                continue
            fields(supplied, 'key '+' '.join(arms))
            end = entry+(slot+3)*SECOND
            chosen, stable = select(updates, end-SECOND, end, receipt_error)
            require(stable and chosen is not None and label(supplied['key']) == chosen.key)
            for arm in arms:
                if supplied[arm] is not None:
                    projected = pixel(supplied[arm]) if derived is None else supplied[arm]
                    pairs[arm][bit] = projected, anchors[frame]
        for arm in ARMS:
            counts[arm+'_pairs'] += len(pairs[arm])
            counts[arm+'_scores'] += check_score(window[arm], pairs[arm], focal)
        counts['shared_pairs'] += len(pairs['control'].keys() & pairs['forward'].keys())
        if direction is not None:
            counts.update(direction(pairs, focal))
            if observe_window is not None:
                observe_window(pairs)
    return counts
