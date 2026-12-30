"""Exact time-association sensitivity for the archived 30 Hz camera and 1 Hz replay."""
import numpy as np

from .pixel_clock import RECEIPTS
from .projection_anchors import ARMS, BITS
from .report_projection import CUT, FPS, LOCK, MAX_GAP

RATE = 240
OFFSETS = tuple(range(-6, 7))
ZERO = OFFSETS.index(0)


def integer_matches(slots, age, kept):
    """Cover every breakpoint and one interior point per gap with exact ticks."""
    if (FPS != 30 or LOCK != 60 or MAX_GAP != .05
            or not np.array_equal(RECEIPTS, np.arange(3, 15))
            or slots.ndim != 1 or slots.dtype.kind != 'i'
            or np.any(slots < LOCK) or np.any(np.diff(slots) <= 0)
            or kept.dtype.kind != 'b' or age.ndim != 2 or age.shape[1] != 12
            or kept.shape != age.shape or not np.isfinite(age).all()
            or np.any((age < .325-1.e-12) | (age > .675+1.e-12))
            or not np.allclose(age*40, np.rint(age*40), rtol=0., atol=1.e-12)):
        raise ValueError('off the archived timing lattice')
    target = np.rint(RATE*(RECEIPTS-age)).astype(int)[None] + np.array(OFFSETS)[:, None, None]
    if not len(slots):
        return np.full(target.shape, -1, int)
    # The receipt is at least 300 ms after the target, so neither the
    # receipt nor the 2 s lock can restrict an otherwise eligible exposure.
    at = slots.astype(int)*8
    right = np.searchsorted(at, target)
    left = np.maximum(0, right-1)
    right = np.minimum(right, len(at)-1)
    j = np.where(abs(at[left]-target) <= abs(at[right]-target), left, right)
    return np.where(kept[None] & (abs(at[j]-target) <= 12), j, -1)


def events(delta, mask):
    """Axes are offset, arm, recording, then the repeated scheduled windows."""
    if (mask.ndim < 4 or mask.shape[:2] != (len(OFFSETS), len(ARMS))
            or delta.shape != (*mask.shape, 2) or mask.dtype.kind not in 'ui'
            or mask.max() > 15 or mask.min() < 0):
        raise ValueError('unmatched condition axes')
    usable = BITS[mask] >= 2
    if np.isinf(delta).any() or not (np.isfinite(delta) == usable[..., None]).all():
        raise ValueError('inconsistent score and report support')
    warn = np.linalg.norm(delta, axis=-1) >= CUT
    paired = usable & (mask == mask[:, :1])
    response = paired & warn & ~warn[:, :1]
    response[:, 0] = warn[:, 0]
    stable = response.all(axis=0)
    possible = response.any(axis=0)
    nominal = response[ZERO]
    supported = paired.all(axis=0)
    same = ((mask == mask[ZERO]) & (mask[:, :1] == mask[ZERO, :1])).all(axis=0)
    # Use a fixed priority to partition failures. A warning on the unchanged
    # reports is itself the outcome of interest for the control row.
    diverted = nominal & supported & warn[:, :1].any(axis=0)
    diverted[0] = False
    return response, dict(at_zero=nominal, any_offset=possible, all_offsets=stable,
                          only_nonzero=possible & ~nominal, lost_support=nominal & ~supported,
                          new_control=diverted, quiet=nominal & supported & ~stable & ~diverted,
                          changed_membership=nominal & ~same, stable_same_membership=stable & same,
                          supported_zero=paired[ZERO], supported_all=supported)


def summarize(profile, clock, passages, records):
    delta, mask = (np.stack(blocks, axis=2) for blocks in zip(*records, strict=True))
    response, fields = events(delta, mask)
    groups = np.asarray(passages)
    unique = np.unique(groups)
    if len(unique) < 2 or groups.shape != (mask.shape[2],):
        raise ValueError('expected grouped recordings')
    for k, (axis, m) in enumerate(ARMS):
        x = fields['all_offsets'][k]
        rates = np.array([x[groups == g].mean() for g in unique])*100.
        omit = (rates.sum()-rates)/(len(unique)-1)
        row = dict(profile=profile, clock=clock, axis=axis, shift_m=m,
                   endpoint='new' if m else 'warning', scheduled=x.size, passages=len(unique))
        row.update({name: int(values[k].sum()) for name, values in fields.items()})
        if (row['at_zero'] != sum(row[key] for key in ('all_offsets', 'lost_support', 'new_control', 'quiet'))
                or row['any_offset'] != row['at_zero'] + row['only_nonzero']):
            raise ValueError('unbalanced event counts')
        row.update(pooled_pct=round(float(x.mean()*100), 6),
                   equal_pct=round(float(rates.mean()), 6),
                   omit_low_pct=round(float(omit.min()), 6), omit_high_pct=round(float(omit.max()), 6),
                   passages_with_event=int((rates > 0).sum()))
        row.update({f'events_{tick:+d}': int(response[j, k].sum()) for j, tick in enumerate(OFFSETS)})
        yield row
