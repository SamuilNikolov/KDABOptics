"""Offline rooftop replay inventory. Times are integer microseconds, relative to one origin."""
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass

SECOND = 1_000_000
TOLERANCE = 50_000


@dataclass(frozen=True)
class Packet:
    key: str
    receipt: int
    state: tuple | None


def distinct(packets):
    """Keep the first receipt, even if it precedes the interval of interest."""
    first = {}
    previous = None
    for p in packets:
        if previous is not None and p.receipt < previous:
            raise ValueError('receipt order')
        previous = p.receipt
        if p.key in first and p.state != first[p.key].state:
            raise ValueError('conflicting update')
        first.setdefault(p.key, p)
    return list(first.values())


def select(packets, left, right, error):
    """Return the last new update in (left,right] and stability under receipt jitter."""
    chosen = next((p for p in reversed(packets) if left < p.receipt <= right), None)
    if chosen is None:
        return None, False
    stable = left < chosen.receipt - error and chosen.receipt + error <= right
    # Another distinct update could move into the bin and replace the winner.
    if stable and error:
        stable = not any(p is not chosen and p.receipt + error > left
                         and p.receipt - error <= right
                         and p.receipt + error >= chosen.receipt - error
                         for p in packets)
    return chosen, stable


def pair(times, lock, p, frame_error, receipt_error, stable):
    """A fixed pair can satisfy the tolerance without being the only possible pair."""
    if p.state is None:
        return 'unknown_epoch'
    lo, hi = p.state
    if hi > p.receipt + receipt_error or lo + hi > 2*p.receipt:
        return 'epoch_after_receipt'
    first = bisect_left(times, lock)
    end = bisect_right(times, p.receipt)
    if first >= end:
        return 'no_exposure'
    # Double integer times preserve half-microsecond midpoints and earlier ties.
    if lo + hi < 2*lock:
        return 'epoch_before_lock'
    j = bisect_left(times, (lo + hi + 1) // 2, first, end)
    t = min(times[max(first, j - 1):min(end, j + 1)],
            key=lambda x: (abs(2*x - lo - hi), x))
    if abs(2*t - lo - hi) > 2*TOLERANCE:
        return 'no_exposure'
    if not stable:
        return 'receipt_sensitive'
    if (t - frame_error < lock or t + frame_error > p.receipt - receipt_error
            or lo < lock or hi > p.receipt - receipt_error
            or max(abs(t - lo), abs(t - hi)) + frame_error > TOLERANCE):
        return 'pair_sensitive'
    return 'bounded_pair'


def inventory(entry, packets, times, frame_error, receipt_error, epoch_known):
    updates = distinct(packets)
    counts = Counter(duplicates=len(packets) - len(updates))
    slots = []
    lock = entry + 2*SECOND
    for second in range(3, 15):
        right = entry + second*SECOND
        p, stable = select(updates, right - SECOND, right, receipt_error or 0)
        if p is None:
            code = 'no_update'
        elif not epoch_known:
            code = 'unknown_epoch'
        elif receipt_error is None:
            code = 'unknown_receipt_error'
        elif not times:
            code = 'no_camera_clock'
        else:
            code = pair(times, lock, p, frame_error, receipt_error, stable)
        counts[code] += 1
        slots.append(code)
    for i in range(0, 12, 4):
        window = slots[i:i+4]
        bounded = window.count('bounded_pair')
        nominal = bounded + window.count('receipt_sensitive') + window.count('pair_sensitive')
        counts['windows'] += 1
        counts['nominal_windows'] += int(nominal >= 2)
        counts['bounded_windows'] += int(bounded >= 2)
    return counts
