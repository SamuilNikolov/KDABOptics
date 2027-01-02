"""Count updated lateral fits after a first warning without conditioning on completion."""
from typing import NamedTuple


TABLE = 'projection_vector_followup'
DELAYS = (0, 4, 8)
SIGNS = 'BRLU'


class Check(NamedTuple):
    state: str
    sign: str = '-'
    control: bool | None = None
    pairs: str = '-'


def require(ok):
    if not ok:
        raise ValueError('inconsistent follow-up after lateral warning')


def evaluate(control, course, delay):
    """Classify a scheduled update. Ignore all outcomes after the requested cutoff.

    X and S mean zero and one pair. Both lateral copies warned on Q and W,
    which distinguish quiet and warned controls on windows with at least two pairs.
    A course entry is the outcome of fitting all pairs to that point.
    """
    require(type(delay) is int and delay in DELAYS)
    require(isinstance(control, str) and isinstance(course, str) and len(control) == len(course) == 3)
    start = None
    for i, (window, sign) in enumerate(zip(control, course, strict=True)):
        require(window in 'XSQW')
        if start is None:
            if window in 'XS':
                require(sign == '-')
                continue
            start = i
        require(sign in SIGNS)
        if i > start and window == 'X':
            require(sign == course[i-1])
        if i == start + delay//4:
            pairs = {'S': 'one', 'X': 'none'}.get(window, 'multiple')
            if pairs == 'none':
                state = 'held' if sign != 'U' else 'unavailable'
            else:
                state = 'updated' if sign != 'U' else 'unavailable'
            return Check(state, sign, 'W' in control[:i+1], pairs)
    return Check('no_trigger' if start is None else 'past_end')
