"""Apply frozen norm cutoffs to repeated Guarded histories without recalibration."""
import numpy as np

from .projection_repeats import ARMS, DRAWS, NAMES, REPEATS, spread
from .report_projection import CUT


RULES = ('fixed', 'original', 'other_passages')
SHAPE = (len(ARMS), REPEATS+1, DRAWS, 3)
FIELDS = ('usable', 'warnings', 'matched', 'quiet', 'gained', 'cleared')
PAIRS = ((1, 0), (2, 0), (2, 1))


def decisions(delta, mask, original, other):
    if (delta.shape != (*SHAPE, 2) or mask.shape != SHAPE or mask.dtype != np.uint8
            or mask.max() > 15 or np.isinf(delta).any() or not np.isfinite([original, other]).all()
            or min(original, other) < 0.):
        raise ValueError('bad comparison inputs')
    valid = (mask & (mask-1)) != 0
    if np.any(np.isfinite(delta) != valid[..., None]):
        raise ValueError('missing or spurious residual')
    score = np.linalg.norm(delta, axis=-1)
    alert = np.stack((score >= CUT, score > original, score > other))
    code = np.where(valid, 1+alert, 0).astype('u1')
    present = code > 0
    same = present & (mask == mask[:1])
    quiet = same & ~alert[:, :1]
    gained = quiet & alert
    cleared = same & ~alert & alert[:, :1]
    counts = np.stack([x.sum((-1, -2)) for x in (present, alert, same, quiet, gained, cleared)], axis=-1)
    return code, counts


def metrics(counts, groups):
    """One rule and age. Preserve passage units before aggregating each panel."""
    if (counts.shape != (len(groups), len(ARMS), REPEATS+1, len(FIELDS)) or counts.dtype.kind != 'i'
            or (counts < 0).any() or (counts > 3*DRAWS).any()):
        raise ValueError('invalid per-view counts')
    u, w, m, q, g, c = np.moveaxis(counts, -1, 0)
    if ((w > u).any() or (m > np.minimum(u, u[:, :1])).any() or (q > m).any() or (g > q).any()
            or (c > m-q).any() or (m-q-c+g > w).any() or (w > u-q-c+g).any()):
        raise ValueError('inconsistent membership counts')
    scheduled = len(groups)*DRAWS*3
    views = [counts[groups == j] for j in np.unique(groups)]
    totals = np.stack([x.sum(0) for x in views])
    support, events = totals[..., 0], totals[..., 1]
    if (support == 0).any():
        raise ValueError('empty passage subset')
    sizes = np.array([len(x)*DRAWS*3 for x in views])[:, None]
    numbers = counts.sum(0)
    control = 20*numbers[0, :, 1] <= numbers[0, :, 0]
    by_group = 20*events[:, 0] <= support[:, 0]
    result = {}
    for j, (axis, _) in enumerate(ARMS):
        n, warned, matched, quiet, gained, cleared = numbers[j].T
        values = dict(usable=n, warnings=warned, coverage_pct=100.*n/scheduled, response_pct=100.*warned/n,
                      equal_coverage_pct=(100.*support[:, j]/sizes).mean(0),
                      equal_response_pct=(100.*events[:, j]/support[:, j]).mean(0),
                      coverage_ok=(3*n >= 2*scheduled).astype(int))
        if not j:
            values.update(control_ok=control.astype(int), passages_ok=by_group.sum(0),
                          every_passage_ok=by_group.all(0).astype(int))
        else:
            response = 10*warned >= 9*n
            values.update(matched=matched, quiet=quiet, gained=gained, cleared=cleared,
                          equal_new_pct=(100.*totals[:, j, :, 4]/sizes).mean(0),
                          response_ok=response.astype(int),
                          all_ok=(control & response & (3*n >= 2*scheduled)).astype(int))
        for key, x in values.items():
            result[axis, key] = x
    return result


def summarize(data, groups):
    if (data.shape != (2, 55, len(RULES), *SHAPE[:2], len(FIELDS)) or groups.shape != (55,)
            or len(np.unique(groups)) != 9):
        raise ValueError('incomplete repeated histories')
    scores = [[metrics(age[:, j], groups) for j in range(len(RULES))] for age in data]
    for axis, key in scores[0][0]:
        for idx, scenarios in enumerate(scores):
            for j, rule in enumerate(RULES):
                x = scenarios[j][axis, key]
                yield row(NAMES[idx], rule, axis, key, x, False)
                if idx:
                    yield row('late_minus_shared', rule, axis, key, x-scores[0][j][axis, key], True)
            for a, b in PAIRS:
                yield row(NAMES[idx], RULES[a]+'_minus_'+RULES[b], axis, key,
                          scenarios[a][axis, key]-scenarios[b][axis, key], True)


def row(clock, rule, axis, key, x, paired):
    indicator = key.endswith('_ok') and key != 'passages_ok'
    return dict(clock=clock, rule=rule, axis=axis, measure=key, repeats=REPEATS, scheduled=55*DRAWS*3,
                passed=int(x[1:].sum()) if indicator and not paired else None,
                added=int((x[1:] == 1).sum()) if indicator and paired else None,
                removed=int((x[1:] == -1).sum()) if indicator and paired else None,
                **spread(x))
