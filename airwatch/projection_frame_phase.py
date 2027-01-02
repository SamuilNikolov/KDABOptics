"""Exact phase cells for a common ±1 ms request perturbation on the 30 Hz replay."""
from dataclasses import dataclass


# 60,000 units/s. The archived replay has 240 ticks/s and even-tick boundaries.
HALF_FRAME = 1000
BOUNDARY = 500
RADIUS = 60


@dataclass(frozen=True)
class Cell:
    start: int
    end: int
    nominal_tick: int
    test_ticks: tuple[int, ...]

    @property
    def width(self):
        return self.end - self.start


def representative(t):
    """Use the exact boundary, otherwise the archived midpoint of its open region."""
    q, remainder = divmod(t, BOUNDARY)
    return 2*q + int(remainder != 0)


def cells():
    edges = range(-HALF_FRAME, HALF_FRAME+1, BOUNDARY)
    cuts = sorted({t+d for t in edges for d in (-RADIUS, 0, RADIUS)
                   if abs(t+d) <= HALF_FRAME})
    # Preserve singleton boundaries for extrema. Only open cells contribute to a mean.
    for a, b in zip(cuts, [*cuts[1:], None], strict=True):
        for end in ((a, b) if b is not None else (a,)):
            x = (a+end)//2
            lo, hi = representative(x-RADIUS), representative(x+RADIUS)
            yield Cell(a, end, representative(x), tuple(range(lo, hi+1)))
