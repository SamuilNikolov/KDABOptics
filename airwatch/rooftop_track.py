"""Verify declared image indices against a frozen track in a private rooftop rehearsal."""
from collections import Counter

from .rooftop_manifest import integer, require
from .rooftop_schedule import SECOND, inventory


METRICS = ('recorded_pairs', 'recorded_windows', 'recorded_only_pairs', 'track_only_pairs',
           'eligible_pairs', 'eligible_windows', 'changed_frame_pairs', 'stable_track_pairs',
           'stable_matched_windows')


def bounded(entry, reports, times, frame_error, radio, indices):
    """Return recording indices, never positions within the filtered track."""
    known, error, _ = radio
    picks = []

    def observe(j, stable):
        picks.append((None if j is None else indices[j], stable))

    inventory(entry, reports, [times[i] for i in indices], frame_error, error, known,
              observe_pair=observe)
    return picks


def assignments(entry, reports, times, frame_error, radio, indices, eligible):
    """Keep slots bounded both on the recording and on the selected track."""
    require(type(indices) is list)
    previous = -1
    for i in indices:
        require(previous < integer(i) < len(times) and entry <= times[i] < entry + 15*SECOND)
        previous = i
    prefix = sum(times[i] < entry + 2*SECOND for i in indices)
    empty = [(None, False)]*12
    recorded = bounded(entry, reports, times, frame_error, radio, range(len(times))) if eligible else empty
    tracked = bounded(entry, reports, times, frame_error, radio, indices) if eligible and prefix >= 15 else empty
    counts, windows = Counter(), []
    for start in range(0, 12, 4):
        frames, stable_mask, available = [], 0, 0
        for bit in range(4):
            i, _ = recorded[start+bit]
            j, stable = tracked[start+bit]
            counts['recorded_pairs'] += i is not None
            counts['recorded_only_pairs'] += i is not None and j is None
            counts['track_only_pairs'] += i is None and j is not None
            available += i is not None
            if i is None or j is None:
                frames.append(None)
                continue
            frames.append(j)
            counts['eligible_pairs'] += 1
            counts['changed_frame_pairs'] += i != j
            if stable:
                stable_mask |= 1 << bit
                counts['stable_track_pairs'] += 1
        counts['recorded_windows'] += available >= 2
        mask = sum(1 << bit for bit, j in enumerate(frames) if j is not None)
        counts['eligible_windows'] += mask.bit_count() >= 2
        windows.append((mask, frames, stable_mask))
    return counts, windows


def validate_indices(frames, mask, expected):
    require(type(frames) is list and len(frames) == 4)
    for bit, item in enumerate(frames):
        if integer(mask) & (1 << bit):
            require(integer(item) == expected[bit])
        else:
            require(item is None)
