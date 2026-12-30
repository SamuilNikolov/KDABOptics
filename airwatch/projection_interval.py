"""Shared timing uncertainty on recorded camera tracks, accounting for all breakpoints."""
import numpy as np

from .pixel_clock import RECEIPTS
from .projection_anchors import ARMS, BITS
from .projection_retiming import OFFSETS, RATE
from .projection_terms import paired
from .report_projection import CUT, FPS, LOCK, MAX_GAP


WIDE = tuple(range(-30, 7))
BANDS = (OFFSETS, WIDE)


def indices(slots, age, received):
    """Integer nearest-frame decisions on the 30 Hz recording and 25 ms clock grid."""
    if (RATE != 240 or FPS != 30 or MAX_GAP != .05 or LOCK != 60
            or not np.array_equal(RECEIPTS, np.arange(3, 15))
            or slots.ndim != 1 or slots.dtype.kind != 'i' or np.any(slots < LOCK)
            or np.any(np.diff(slots) <= 0) or age.shape != received.shape
            or received.dtype.kind != 'b' or age.ndim != 2 or age.shape[1] != 12
            or not np.isfinite(age).all() or np.any((age < .325-1.e-12) | (age > .675+1.e-12))
            or not np.allclose(age*40, np.rint(age*40), rtol=0., atol=1e-12)):
        raise ValueError('outside sampled clock model')
    requested = np.rint(RATE*(RECEIPTS-age)).astype(int)[None] + np.array(WIDE)[:, None, None]
    chosen = np.full(requested.shape, -1, int)
    if not len(slots):
        return chosen
    times = slots.astype(int)*8
    right = np.searchsorted(times, requested)
    left = np.maximum(0, right-1)
    right = np.minimum(right, len(times)-1)
    # The latest request precedes receipt by at least 300 ms. Any later
    # exposure than the receipt would be outside the 50 ms tolerance.
    j = np.where(abs(times[left]-requested) <= abs(times[right]-requested), left, right)
    ok = (received[None] & (requested >= LOCK*8) & (times[j] <= RATE*RECEIPTS)
          & (abs(times[j]-requested) <= 12))
    chosen[ok] = j[ok]
    return chosen


def codes(delta, mask):
    if (mask.ndim != 4 or mask.shape[:2] != (len(WIDE), len(ARMS)) or mask.shape[-1] != 3
            or mask.dtype != np.uint8 or np.any(mask > 15) or delta.shape != (*mask.shape, 2)
            or np.isinf(delta).any() or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None])):
        raise ValueError('invalid membership or residuals')
    return np.where(BITS[mask] >= 2, 1+(np.linalg.norm(delta, axis=-1) >= CUT), 0).astype('u1')


def outcomes(calls, mask, j):
    """Reduce within an encounter before testing whether an event persists across time."""
    if (calls.shape != mask.shape or calls.ndim != 5 or calls.shape[2] != len(ARMS)
            or calls.shape[-1] != 3 or not 0 <= j < len(ARMS) or mask.dtype != np.uint8
            or np.any(mask > 15) or not np.isin(calls, (0, 1, 2)).all()
            or np.any((calls > 0) != (BITS[mask] >= 2))):
        raise ValueError('incompatible decisions')
    support = (calls[:, :, 0] > 0) & (mask[:, :, j] == mask[:, :, 0])
    eligible = support & ((calls[:, :, 0] == 1) if j else True)
    hit = eligible & (calls[:, :, j] == 2)
    full = support.all(-1)
    quiet = eligible.all(-1)
    first = quiet & hit.any(-1)
    same = first.all(1) & hit.all(1).any(-1)
    return (support, eligible, hit, hit.all(1)), (full, quiet, first, same)


def flags(support, eligible, event, same, zero):
    if (event.shape != support.shape or event.shape != eligible.shape
            or np.any(event & ~eligible) or np.any(eligible & ~support)
            or not 0 < zero < event.shape[1]-1):
        raise ValueError('invalid outcome')
    base = event[:, zero]
    all_support = support.all(1)
    all_eligible = eligible.all(1)
    always = event.all(1)
    ever = event.any(1)
    end = event[:, [0, -1]]
    both, either = end.all(1), end.any(1)
    return dict(nominal_support=support[:, zero], supported_all=all_support,
                supported_any=support.any(1), nominal_eligible=eligible[:, zero],
                eligible_all=all_eligible, nominal=base, persistent=always, possible=ever,
                lost_support=base & ~all_support, lost_control=base & all_support & ~all_eligible,
                lost_warning=base & all_eligible & ~always, gained=ever & ~base,
                same_window=same, moving_window=always & ~same,
                endpoints_all=both, endpoints_any=either, endpoints_false=both & ~always,
                endpoints_missed=ever & ~either, three_all=both & base, three_any=either | base,
                three_false=both & base & ~always, three_missed=ever & ~either & ~base)


def summarize(profile, clock, calls, mask, passages, seeds):
    if calls.shape[1] != len(WIDE):
        raise ValueError('missing offset')
    for band in BANDS:
        times = [WIDE.index(x) for x in band]
        c, b = calls[:, times], mask[:, times]
        for j, (axis, m) in enumerate(ARMS):
            for unit, vals in zip(('window', 'encounter'), outcomes(c, b, j)):
                out = flags(*vals, band.index(0))
                base, stable = out['nominal'], out['persistent']
                stats = {}
                for tag, y in (('stable', stable), ('lost', base & ~stable),
                               ('false', out['three_false']), ('missed', out['three_missed'])):
                    stats[tag+'_pooled_pct'] = round(float(y.mean()*100.), 6)
                    a = paired(np.zeros_like(y), y, passages, seeds)
                    stats.update({tag+'_'+key: value for key, value in a.items()})
                yield dict(profile=profile, clock=clock, axis=axis, shift_m=m, unit=unit,
                           start_ms=round(1000*band[0]/RATE), end_ms=round(1000*band[-1]/RATE),
                           scheduled=base.size, **{k: int(v.sum()) for k, v in out.items()}, **stats)
