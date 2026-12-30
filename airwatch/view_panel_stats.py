"""Paired decisions and descriptive sensitivity for the fixed viewpoint panel."""
import numpy as np

from .report_projection import CUT

VIEWS = ('near', 'oblique')
BITS = np.array([i.bit_count() for i in range(16)])


def decisions(delta, masks):
    """Inputs have axes flight, view, history, window and lastly component for delta."""
    if (masks.ndim != 4 or masks.shape[1] != 2 or masks.shape[-1] != 3
            or delta.shape != (*masks.shape, 2) or not delta.size
            or masks.dtype.kind not in 'ui' or masks.min() < 0 or masks.max() > 15):
        raise ValueError('bad window axes or mask')
    supported = BITS[masks] >= 2
    if (np.isinf(delta).any() or not (np.isfinite(delta) == supported[..., None]).all()):
        raise ValueError('residual does not match packet support')
    warn = supported & (np.linalg.norm(delta, axis=-1) >= CUT)
    return supported, warn


def paired(control, reference, shifted, treatment):
    """Retain all opportunities. A coverage change by itself earns no credit."""
    if reference.shape != treatment.shape:
        raise ValueError('paired views need the same flight and schedule')
    usable0, warning0 = decisions(control, reference)
    usable, warning = decisions(shifted, treatment)
    both = usable & usable0
    aligned = both & (reference == treatment)
    quiet = aligned & ~warning0
    common = quiet.all(axis=1) & (reference[:, 0] == reference[:, 1])
    return dict(control_usable=usable0, control_warning=warning0, usable=usable, warning=warning,
                only_control=usable0 & ~usable, only_shifted=usable & ~usable0,
                neither=~usable & ~usable0, different_mask=both & ~aligned, paired=aligned,
                quiet=quiet, new=quiet & warning, cleared=aligned & warning0 & ~warning,
                both_warn=aligned & warning0 & warning, both_quiet=quiet & ~warning,
                common=np.broadcast_to(common[:, None], usable.shape),
                common_warn=common[:, None] & warning)


def counts(flags):
    out = []
    for i, view in enumerate(VIEWS):
        total = flags['new'][:, i].size
        row = {name: int(values[:, i].sum()) for name, values in flags.items()}
        if (row['paired']+row['only_control']+row['only_shifted']+row['neither']+row['different_mask'] != total
                or row['new']+row['cleared']+row['both_warn']+row['both_quiet'] != row['paired']):
            raise ValueError('incomplete status partition')
        out.append(dict(view=view, scheduled=total, **row))
    return out


def leave_out(difference, group):
    """Range of equal-flight mean differences after withholding each whole group."""
    if difference.ndim != 1 or group.shape != difference.shape or np.unique(group).size < 2:
        raise ValueError('need at least two groups')
    means = [float(np.mean(difference[group != k])) for k in np.unique(group)]
    return dict(low_pp=round(min(means), 6), high_pp=round(max(means), 6))


def contrast(flags, aircraft):
    """Percentage points over all scheduled windows. Restricted rates use pooled support."""
    new = flags['new']
    if np.asarray(aircraft).shape != (len(new),):
        raise ValueError('aircraft grouping missing')
    flights = np.arange(len(new))
    wins = new[:, 1] & ~new[:, 0]
    losses = new[:, 0] & ~new[:, 1]
    by_flight = (wins.sum((1, 2))-losses.sum((1, 2)))*100./wins[0].size
    common = flags['common'][:, 0]
    restricted = flags['common_warn']
    if (not np.array_equal(common, flags['common'][:, 1])
            or not np.array_equal(restricted, new & common[:, None])):
        raise ValueError('inconsistent restricted subset')
    n = int(common.sum())
    pairs = restricted.sum(axis=(0, 2, 3))
    subset = round(float(pairs[1]-pairs[0])*100./n, 6) if n else None
    row = dict(flights=len(new), scheduled=wins.size, oblique_only=int(wins.sum()),
               near_only=int(losses.sum()), both_new=int((new[:, 0] & new[:, 1]).sum()),
               difference_pp=round(float(by_flight.mean()), 6),
               improved=int((by_flight > 0).sum()), tied=int((by_flight == 0).sum()),
               worsened=int((by_flight < 0).sum()), common=n,
               common_flights=int(common.any(axis=(1, 2)).sum()),
               common_near=int(pairs[0]), common_oblique=int(pairs[1]), common_difference_pp=subset)
    for name, groups in [('omit_flight', flights), ('omit_type', np.asarray(aircraft))]:
        for key, value in leave_out(by_flight, groups).items():
            row[name+'_'+key] = value
    return row, by_flight
