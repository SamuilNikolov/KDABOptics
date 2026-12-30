"""Paired rightward versus forward warnings under two passage weightings."""
import numpy as np

from .projection_repeats import DRAWS, REPEATS, spread


CELLS = ('unavailable', 'control_warning', 'neither', 'along_only', 'right_only', 'both')
BITS = np.array([i.bit_count() for i in range(16)])


def classify(code, mask):
    """Count one mutually exclusive outcome per scheduled window, by repeat."""
    if (code.ndim != 3 or code.shape[0] != 3 or min(code.shape) < 1 or code.shape != mask.shape
            or mask.dtype != np.uint8 or code.dtype != np.uint8 or mask.max() > 15 or code.max() > 2
            or np.any((code != 0) != (BITS[mask] >= 2)) or np.any(mask != mask[0])):
        raise ValueError('common membership required for all three directions')
    control, along, right = code
    index = np.where(control == 1, 2+(along == 2)+2*(right == 2), control == 2)
    return np.stack([(index == i).sum(-1) for i in range(len(CELLS))], axis=-1)


def paired(cells):
    """Passage x panel x joint cell counts. Retain every scheduled window."""
    if (cells.ndim != 3 or cells.shape[2] != len(CELLS) or cells.dtype.kind != 'i'
            or min(cells.shape) < 1 or np.any(cells < 0)):
        raise ValueError('invalid joint counts')
    scheduled = cells.sum(-1)
    if np.any(scheduled < 1) or np.any(scheduled != scheduled[:, :1]):
        raise ValueError('passage allocation changed')
    unavailable, warned, neither, along, right, both = np.moveaxis(cells, -1, 0)
    quiet = neither+along+right+both
    delta = right-along
    out = {'no_quiet': (quiet == 0).sum(0), 'positive': (delta > 0).sum(0),
           'negative': (delta < 0).sum(0), 'zero': ((delta == 0) & (quiet > 0)).sum(0)}
    for i, label in enumerate(CELLS):
        out['count_'+label] = cells[:, :, i].sum(0)
    out['count_quiet'] = quiet.sum(0)
    out['count_difference'] = delta.sum(0)
    if np.any(out['count_quiet'] == 0):
        raise ValueError('no conditional evidence in a panel')

    for label in ('pooled', 'equal'):
        def rate(x):
            if label == 'pooled':
                return 100*x.sum(0)/scheduled.sum(0)
            return 100*(x/scheduled).mean(0)

        for key, x in [('usable', scheduled-unavailable), ('control', warned), ('quiet', quiet),
                       ('along', along+both), ('right', right+both), ('difference', delta)]:
            out[label+'_'+key] = rate(x)
        out[label+'_conditional'] = 100*rate(delta)/rate(quiet)

    # Symmetric product identity on each repeat, before computing any averages.
    mid_cond = (out['pooled_conditional']+out['equal_conditional'])/200
    mid_quiet = (out['pooled_quiet']+out['equal_quiet'])/200
    for key in ('usable', 'control', 'quiet', 'conditional', 'difference'):
        diff = out['pooled_'+key]-out['equal_'+key]
        if key == 'difference':
            out['weight_total'] = diff
        elif key == 'conditional':
            out['weight_conditional'] = diff*mid_quiet
        else:
            out['weight_'+key] = diff*mid_cond*(-1 if key == 'control' else 1)
    for left, a, b in [('total', 'quiet', 'conditional'), ('quiet', 'usable', 'control')]:
        np.testing.assert_allclose(out['weight_'+left], out['weight_'+a]+out['weight_'+b], atol=1e-11, rtol=0.)
    return out


def summarize(clock, cells):
    if (cells.shape != (9, REPEATS+1, len(CELLS)) or np.any(cells.sum(-1) % (3*DRAWS))
            or np.any(cells.sum((0, 2)) != 55*3*DRAWS)):
        raise ValueError('incomplete recordings')
    full = paired(cells)
    reduced = [paired(np.delete(cells, i, 0)) for i in range(len(cells))]
    for key in ('pooled_difference', 'equal_difference', 'weight_total', 'weight_quiet', 'weight_conditional'):
        values = np.stack([s[key] for s in reduced])
        full[key+'_omit_min'] = values.min(0)
        full[key+'_omit_max'] = values.max(0)
    for key, values in full.items():
        if key.startswith('count_'):
            unit = 'windows'
        elif key.startswith(('pooled_', 'equal_')):
            unit = 'pp' if 'difference' in key or 'conditional' in key else 'pct'
        elif key.startswith('weight_'):
            unit = 'pp'
        else:
            unit = 'passages'
        yield dict(clock=clock, measure=key, unit=unit, passages=9, scheduled=55*3*DRAWS,
                   repeats=REPEATS, **spread(values))
