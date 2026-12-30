"""Partition a continuous shift of the requested image times on a fixed optical track."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True)
class Region:
    """Endpoints in quarter units. Equal endpoints denote a point, otherwise an open interval."""
    left4: int
    right4: int
    slots: tuple[int | None, ...]

    def contains(self, offset4):
        return self.left4 < offset4 < self.right4 or self.left4 == self.right4 == offset4


def partition(times, requests, receipts, *, lock, tolerance, start, end):
    """Integer timestamps in the same unit. Slot index -1 means unmatched, None means absent.

    The common offset shifts requests only. Lock, receipt and exposure times are fixed.
    Do not use the number or width of regions as a probability distribution.
    """
    times, requests, receipts = tuple(times), tuple(requests), tuple(receipts)
    if (not receipts or len(requests) != len(receipts)
            or any(type(t) is not int for t in (lock, tolerance, start, end, *times, *receipts))
            or any(q is not None and type(q) is not int for q in requests)
            or tolerance < 0 or start > end
            or any(a >= b for a, b in pairwise(times)) or any(a > b for a, b in pairwise(receipts))):
        raise ValueError('invalid schedule or interval')

    # All nearest-frame changes occur at a midpoint of two consecutive candidates.
    # Other boundaries are integer times. In quarter units each cut is even, so a
    # midpoint between successive cuts gives an exact interior representative.
    cuts = {4*start, 4*end}
    windows = []
    for q, r in zip(requests, receipts, strict=True):
        if q is None:
            windows.append((None, r, ()))
            continue
        lo = bisect_left(times, max(lock, q+start-tolerance))
        hi = bisect_right(times, min(r, q+end+tolerance))
        relative = tuple(4*(t-q) for t in times[lo:hi])
        first, last = 4*(lock-q), 4*(r-q)
        cuts.update((first, last))
        for t in relative:
            cuts.update((t-4*tolerance, t+4*tolerance))
        cuts.update((x+y)//2 for x, y in pairwise(relative))
        windows.append((first, last, (lo, relative)))

    def choose(x, first, last, candidates):
        if first is None:
            return None
        lo, rel = candidates
        if not rel or not first <= x <= last:
            return -1
        j = bisect_left(rel, x)
        if j and (j == len(rel) or x-rel[j-1] <= rel[j]-x):
            j -= 1
        return lo+j if abs(rel[j]-x) <= 4*tolerance else -1

    def region(left, right):
        x = (left+right)//2
        return Region(left, right, tuple(choose(x, *w) for w in windows))

    ordered = sorted(t for t in cuts if 4*start <= t <= 4*end)
    pieces = [region(ordered[0], ordered[0])]
    for a, b in pairwise(ordered):
        pieces.extend((region(a, b), region(b, b)))
    return tuple(pieces)
