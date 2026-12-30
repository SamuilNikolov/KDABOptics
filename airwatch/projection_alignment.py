"""Translation and timing sensitivity of already formed image residuals."""
import numpy as np

from .projection_retiming import ARMS, BITS, CUT


BUDGETS = (0., .25, .5, 1.)


def extremes(mask, delta, starts, choices, nominal):
    """Extrema on matched choices only. Retain all support counts and witnesses."""
    a, n = mask.shape
    if (a != len(ARMS) or not n or mask.dtype != np.uint8 or np.any(mask > 15)
            or delta.shape != (a, n, 2) or choices.shape != (n, 4)
            or starts.ndim != 1 or not len(starts) or starts[0] != 0
            or np.any(np.diff(starts) <= 0) or starts[-1] >= n
            or nominal.shape != starts.shape or np.any(nominal < starts)
            or np.any(nominal >= np.r_[starts[1:], n])):
        raise ValueError('bad selection axes')
    x = np.linalg.norm(delta, axis=-1)
    if np.isinf(delta).any() or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None]):
        raise ValueError('inconsistent score and mask')
    paired = (BITS[mask] >= 2) & (mask == mask[:1])
    counts = np.diff(np.r_[starts, n])
    total = np.broadcast_to(counts, (a, len(starts)))
    matched = np.add.reduceat(paired, starts, axis=1, dtype=int)
    result = dict(total=total, matched=matched,
                  base=np.where(paired[:, nominal], x[:, nominal], np.nan))
    for label, fn, missing in [('low', np.minimum, np.inf), ('high', np.maximum, -np.inf)]:
        value = fn.reduceat(np.where(paired, x, missing), starts, axis=1)
        hits = paired & (x == np.repeat(value, counts, axis=1))
        first = np.minimum.reduceat(np.where(hits, np.arange(n), n), starts, axis=1)
        if not np.array_equal(first == n, matched == 0):
            raise ValueError('missing extremum witness')
        result[label] = np.where(matched, value, np.nan)
        # -2 distinguishes no paired choice from a valid choice with a lost report (-1).
        result[label+'_slots'] = np.vstack([choices, [-2]*4])[first]
    return result


def events(smallest, largest, supported, budget):
    """Every allowed translation and every exposure selection must satisfy both tests."""
    if (smallest.shape != largest.shape or smallest.shape != supported.shape
            or supported.dtype.kind != 'b' or smallest.shape[0] != len(ARMS)
            or not np.isfinite(budget) or budget < 0 or budget >= CUT
            or np.any(supported & ~supported[:1])
            or not np.isfinite(smallest[supported]).all() or not np.isfinite(largest[supported]).all()
            or np.any(smallest[supported] < 0) or np.any(largest[supported] < smallest[supported])):
        raise ValueError('invalid support or margin')
    # A quiet control must remain strictly below the inclusive threshold.
    control_ok = np.broadcast_to(largest[:1] < CUT-budget, supported.shape).copy()
    control_ok[0] = True
    arm_ok = smallest >= CUT+budget
    return supported & control_ok & arm_ok, control_ok, arm_ok


def contrasts(values, budget):
    base = values['base']
    initial = np.isfinite(base)
    full = values['matched'] == values['total']
    if (np.any(values['total'] < 1) or np.any(values['matched'] > values['total'])
            or np.any(values['matched'] < 0) or np.any(full & ~initial)
            or np.any(initial & ((base < values['low']) | (base > values['high'])))):
        raise ValueError('inconsistent extrema')
    original = events(base, base, initial, 0.)[0]
    translated = events(base, base, initial, budget)[0]
    timed = events(values['low'], values['high'], full, 0.)[0]
    joint, quiet, warned = events(values['low'], values['high'], full, budget)
    if np.any((joint & ~(translated & timed)) | ((translated | timed) & ~original)):
        raise ValueError('invalid persistence ordering')
    lost = timed & ~joint
    return dict(nominal_support=initial, timing_support=full, nominal=original, translation_only=translated,
                timing_only=timed, joint=joint, lost=lost, control_margin_only=lost & ~quiet & warned,
                warning_margin_only=lost & quiet & ~warned, both_margins=lost & ~quiet & ~warned)


def summarize(profile, clock, groups, records):
    groups = np.asarray(groups)
    unique = np.unique(groups)
    if len(unique) < 2 or len(groups) != len(records):
        raise ValueError('expected multiple passages')
    values = {k: np.stack([r[k] for r in records], axis=1)
              for k in ('total', 'matched', 'base', 'low', 'high')}
    previous = None
    for b in BUDGETS:
        flags = contrasts(values, b)
        if previous is not None and np.any(flags['joint'] & ~previous):
            raise ValueError('persistence increased')
        previous = flags['joint']
        for k, (axis, m) in enumerate(ARMS):
            x = flags['joint'][k]
            row = dict(profile=profile, clock=clock, axis=axis, shift_m=m, budget=b,
                       endpoint='new' if m else 'warning', scheduled=x.size,
                       choices=int(values['total'][k].sum()))
            row.update({name: int(arr[k].sum()) for name, arr in flags.items()})
            if row['lost'] != row['control_margin_only']+row['warning_margin_only']+row['both_margins']:
                raise ValueError('incomplete loss partition')
            rates = np.array([x[groups == g].mean() for g in unique])*100.
            omitted = (rates.sum()-rates)/(len(unique)-1)
            row.update(passages=len(unique), nonzero=int((rates > 0).sum()))
            for name, value in [('pooled_pct', x.mean()*100), ('equal_pct', rates.mean()),
                                ('omit_low_pct', omitted.min()), ('omit_high_pct', omitted.max())]:
                row[name] = round(float(value), 6)
            yield row
