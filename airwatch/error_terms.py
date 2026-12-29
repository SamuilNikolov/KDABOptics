"""Account for simulated horizontal error on frozen comparison support."""
import numpy as np

from .pixel_clock import RECEIPTS, evaluate, interpolate, samples, windows

TERMS = ('image', 'clock', 'extra', 'jitter', 'noise')


def components(truth, optical, age, extra_s, jitter, reports, valid):
    """Truth is used only here for retrospective scoring, never in the optical fit."""
    if (truth.shape != (131, 6) or not np.isfinite(truth).all() or age.shape != valid.shape
            or age.shape != jitter.shape or age.shape[1:] != (12,) or valid.dtype.kind != 'b'
            or optical.shape != (*valid.shape, 2) or optical.shape != reports.shape
            or not np.isfinite(optical[valid]).all() or not np.isfinite(reports[valid]).all()):
        raise ValueError('incompatible observations')

    def path(t):
        ok, i, j, f = samples(np.broadcast_to(t, valid.shape))
        if not ok[valid].all():
            raise ValueError('trajectory does not support the comparison')
        return interpolate(truth[:, :2], i, j, f)

    base = RECEIPTS - .5
    positions = [optical, path(RECEIPTS-age), path(base), path(base-extra_s),
                 path(base-extra_s+jitter), reports]
    return np.stack([windows(b-a, valid) for a, b in zip(positions, positions[1:])], axis=1)


def signed(x, mean_unit):
    """Return forward and rightward components on the same normalized course axis."""
    norm = np.linalg.norm(mean_unit, axis=1, keepdims=True)
    if (mean_unit.shape != x.shape or x.shape[1:] != (2,) or not np.isfinite(x).all()
            or not np.isfinite(norm).all() or np.any(norm < 1.e-6)):
        raise ValueError('undefined course')
    u = mean_unit/norm
    return (x*u).sum(1), x[:, 0]*u[:, 1]-x[:, 1]*u[:, 0]


def score(terms, residual, direction):
    np.testing.assert_allclose(terms.sum(axis=1), residual[:, :2], rtol=0, atol=1.e-8)
    base = evaluate(residual, direction)
    valid = base['available']
    for label, contribution in [('total', residual[:, :2]), *zip(TERMS, terms.transpose(1, 0, 2))]:
        x = residual.copy()
        x[:, :2] -= contribution
        new = evaluate(x, direction)
        along, right = signed(contribution[valid], direction[valid])
        def avg(data):
            return round(float(data.mean()), 5) if len(data) else None
        out = dict(term=label, scheduled=len(valid), available=int(valid.sum()),
                   along_m=avg(along), right_m=avg(right), absolute_along_m=avg(np.abs(along)),
                   absolute_right_m=avg(np.abs(right)))
        for k in ('false', 'forward', 'backward', 'forward_reverse', 'backward_reverse'):
            out[k] = int(base[k].sum())
            out[k+'_without'] = int(new[k].sum())
            out[k+'_off'] = int((base[k] & ~new[k]).sum())
            out[k+'_on'] = int((~base[k] & new[k]).sum())
        yield out
