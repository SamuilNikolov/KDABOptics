"""Encounter decisions with frozen boundaries when the requested image time is uncertain."""
import numpy as np

from .projection_interval import ARMS, BANDS, BITS, CUT, RATE, WIDE
from .projection_terms import paired


RULES = ('fixed', 'window', 'complete', 'other_passages')
FIELDS = ('nominal_support', 'nominal_eligible', 'nominal', 'supported_all', 'eligible_all',
          'persistent', 'variable', 'never', 'nominal_on_eligible')


def decisions(score, mask, limits):
    """Fixed test includes equality. All empirically fitted boundaries exclude ties."""
    if (score.ndim != 4 or score.shape != mask.shape or not score.size or score.shape[-1] != 3
            or mask.dtype != np.uint8 or mask.max() > 15 or score.dtype != np.float64
            or np.isinf(score).any() or np.any(score < 0)
            or not np.array_equal(np.isfinite(score), BITS[mask] >= 2)
            or limits.shape != (len(RULES)-1,) or not np.isfinite(limits).all() or np.any(limits < 0)):
        raise ValueError('incompatible comparison scores')
    alert = np.stack([score >= CUT, *(score > value for value in limits)])
    return np.where(np.isfinite(score), 1+alert, 0).astype('u1')


def reduce_band(code, mask, zero):
    """Inputs ordered by rule, offset, displacement, history and window."""
    if (code.shape[1:] != mask.shape or mask.ndim != 4 or not mask.size or mask.shape[-1] != 3
            or not 0 <= zero < mask.shape[0] or mask.dtype != np.uint8 or mask.max() > 15
            or not np.isin(code, (0, 1, 2)).all() or np.any((code > 0) != (BITS[mask] >= 2))):
        raise ValueError('bad encounter decisions')
    support = ((code > 0) & (mask == mask[:, :1])).all(-1)
    alert = (code == 2).any(-1)
    eligible = support & ~alert[:, :, :1]
    eligible[:, :, 0] = support[:, :, 0]
    use = eligible.all(1)
    nominal = (eligible & alert)[:, zero]
    persistent = use & alert.all(1)
    never = use & ~alert.any(1)
    variable = use & ~persistent & ~never
    return np.stack((support[:, zero], eligible[:, zero], nominal, support.all(1), use,
                     persistent, variable, never, use & nominal), axis=-1)


def collect(code, mask):
    parts = []
    for band in BANDS:
        take = [WIDE.index(i) for i in band]
        parts.append(reduce_band(code[:, take], mask[take], band.index(0)))
    return np.stack(parts)


def percent(x, n):
    return round(100*x/n, 6) if n else None


def summarize(clock, data, groups, seeds):
    if (data.dtype.kind != 'b' or data.shape != (len(groups), len(BANDS), len(RULES),
                                                 len(ARMS), 96, len(FIELDS))):
        raise ValueError('missing results')
    for b, band in enumerate(BANDS):
        for j, (axis, m) in enumerate(ARMS):
            outcomes = data[:, b, :, j]
            common = outcomes[..., FIELDS.index('eligible_all')].all(1)
            fixed = outcomes[:, 0, :, FIELDS.index('persistent')]
            for r, rule in enumerate(RULES):
                flags = dict(zip(FIELDS, np.moveaxis(outcomes[:, r], -1, 0), strict=True))
                n = {key: int(x.sum()) for key, x in flags.items()}
                scheduled = common.size
                hit = flags['persistent']
                lo, den = n['persistent'], n['eligible_all']
                hi = den-n['never']
                if (lo+n['variable'] != hi or not lo <= n['nominal_on_eligible'] <= hi
                        or np.any(hit & ~flags['nominal']) or np.any(common & ~flags['eligible_all'])):
                    raise ValueError('inconsistent interval')
                stats = paired(np.zeros_like(hit), hit, groups, seeds)
                yield dict(clock=clock, rule=rule, axis=axis, shift_m=m,
                           start_ms=round(1000*band[0]/RATE), end_ms=round(1000*band[-1]/RATE),
                           scheduled=scheduled, **n, low_pct=percent(lo, den),
                           nominal_on_eligible_pct=percent(n['nominal_on_eligible'], den),
                           high_pct=percent(hi, den), low_ok=int(20*lo <= den) if not j and den else None,
                           high_ok=int(20*hi <= den) if not j and den else None,
                           common=int(common.sum()), common_persistent=int((common & hit).sum()),
                           added_vs_fixed=int((common & hit & ~fixed).sum()),
                           removed_vs_fixed=int((common & fixed & ~hit).sum()),
                           scheduled_pct=percent(lo, scheduled), **stats)
