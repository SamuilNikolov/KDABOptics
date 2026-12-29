"""Causal spacing choices for a single-worker rear-view search."""
from math import isfinite, log

from .rear_match import SPANS
from .rear_peaks import distinct, peaks

RULES = {'all': (0, 1), 'alternate': (0, 0), 'near1': (1, 5), 'near2': (2, 10)}
MIN_SCORE = .40
MAX_GAP = .18


def select(method, ordinal, gap, previous):
    """The previous candidate must come from this policy's own last search."""
    if ordinal < 0 or not isfinite(gap) or gap < 0:
        raise ValueError('invalid frame order')
    radius, period = RULES[method]
    full = tuple(range(len(SPANS)))
    if method == 'all':
        return full, 'all'
    if method == 'alternate':
        return full[::2], 'alternate'
    if ordinal % period == 0:
        return full, 'refresh'
    if previous is None or gap > MAX_GAP or previous.score < MIN_SCORE:
        return full, 'fallback'
    if not isfinite(previous.score) or not isfinite(previous.spacing) or previous.spacing <= 0.:
        raise ValueError('invalid previous spacing')
    best = min(full, key=lambda i: abs(log(SPANS[i]/previous.spacing)))
    return tuple(i for i in full if abs(i-best) <= radius), 'local'


def search(gray, ref, method, ordinal, gap, previous):
    indices, reason = select(method, ordinal, gap, previous)
    found = distinct(p for j in indices for p in peaks(gray, ref, j))
    return found, indices, reason
