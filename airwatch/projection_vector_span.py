"""Select matched numbers of observations for a retrospective lateral sign comparison."""
from itertools import combinations


RULES = ('early', 'spread', 'late', 'all')


def require(ok):
    if not ok:
        raise ValueError('incompatible paired observation schedules')


def select(slots):
    """Return original receipt indices, preserving each pair's assigned exposure."""
    times = tuple(slots)
    require(all(type(s) is int and 0 <= s < 12 for s in times))
    require(tuple(sorted(set(times))) == times)
    counts = tuple(sum(s//4 == i for s in times) for i in range(3))
    require(min(counts) >= 2)
    k, n = counts[0], len(times)
    # Round j*(n-1)/(k-1) to the nearest integer, choosing the lower rank at a tie.
    ranks = ((2*j*(n-1)+k-2)//(2*(k-1)) for j in range(k))
    spread = tuple(times[r] for r in ranks)
    return dict(early=times[:k], spread=spread, late=times[-k:], all=times)


def anchored(slots):
    """All matched-count subsets retaining the first and last valid receipts."""
    choices = select(slots)
    times = choices['all']
    return tuple((times[0], *inside, times[-1])
                 for inside in combinations(times[1:-1], len(choices['early'])-2))
