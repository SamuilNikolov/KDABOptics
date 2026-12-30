"""Paired contributions to the distance difference for equidistant camera exposures."""
import numpy as np


EPOCHS = ('query', 'shared', 'late100')
WEIGHTS = ('request', 'pair', 'passage')
FIELDS = ('difference', 'optical', 'motion')
SIGNS = ('earlier', 'tie', 'later')
EPS = 1.e-9


def split(errors):
    """Inputs indexed by request, reference time, point (earlier, later, mean), coordinate."""
    if errors.ndim != 4 or errors.shape[1:] != (3, 3, 2) or not np.isfinite(errors).all():
        raise ValueError('invalid midpoint vectors')
    a, b, m = np.moveaxis(errors, 2, 0)
    h = (a[:, :1]-b[:, :1])/2
    if not (np.allclose(a, m+h, rtol=0., atol=1e-10) and np.allclose(b, m-h, rtol=0., atol=1e-10)):
        raise ValueError('inconsistent endpoint vectors')
    x, y = np.linalg.norm(a, axis=-1), np.linalg.norm(b, axis=-1)
    scale = np.divide(4., x+y, out=np.zeros_like(x), where=(x+y)>0)
    q = m[:, :1]
    result = np.stack([x-y, scale*(q*h).sum(-1), scale*((m-q)*h).sum(-1)], axis=-1)
    np.testing.assert_allclose(result[..., 0], result[..., 1:].sum(-1), atol=1e-9, rtol=0.)
    return result


def group_mean(values, key):
    """Average over rows with the same integer key. Return the means and sorted unique keys."""
    unique, ix, n = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    total = np.zeros((len(n), *values.shape[1:]))
    np.add.at(total, ix.ravel(), values)
    return total/n[:, None, None], unique, n


def sign(x):
    return np.where(x < -EPS, 0, np.where(x > EPS, 2, 1))


def summarize(keys, values):
    """Keys contain passage, recording, earlier slot, later slot. One row per paired request."""
    if (values.shape != (len(keys), 3, 3) or keys.shape != (len(keys), 4) or not len(keys)
            or not np.isfinite(values).all() or keys.dtype.kind not in 'iu'
            or np.any(keys[:, 2] >= keys[:, 3])):
        raise ValueError('invalid pair keys or contributions')
    pairs, unique, n = group_mean(values, keys)
    passages, group, _ = group_mean(pairs, unique[:, 0])
    if len(group) < 2:
        raise ValueError('passage omissions need multiple passages')
    labels = sign(values[:, :, 0])
    cross = {f'{a}_to_{b}': int(np.sum((labels[:, 1] == i) & (labels[:, 2] == j)))
             for i, a in enumerate(SIGNS) for j, b in enumerate(SIGNS)}
    panel = dict(slots=len(values), views=len(np.unique(keys[:, 1])), passages=len(group),
                 pairs=len(n), reused=int((n>1).sum()), maximum=int(n.max()), once=int((n==1).sum()))
    for label, obs, ids in zip(WEIGHTS, (values, pairs, passages), (keys[:, 0], unique[:, 0], group),
                               strict=True):
        means = obs.mean(0)
        omit = np.stack([obs[ids != g].mean(0) for g in group])
        inside = sign(np.stack([obs[ids == g].mean(0) for g in group])[:, :, 0])
        for z, epoch in enumerate(EPOCHS):
            counts = {s: int((labels[:, z] == j).sum()) for j, s in enumerate(SIGNS)}
            counts.update({'passage_'+s: int((inside[:, z] == j).sum()) for j, s in enumerate(SIGNS)})
            stats = {field+suffix: float(array[z, k]) for k, field in enumerate(FIELDS)
                     for suffix, array in [('', means), ('_low', omit.min(0)), ('_high', omit.max(0))]}
            yield dict(weight=label, epoch=epoch, **panel, **counts, **stats, **cross)
