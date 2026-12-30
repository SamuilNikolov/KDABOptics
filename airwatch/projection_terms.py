"""Decompose a signed image residual on the original unshifted packet mask."""
import numpy as np

from .projection_anchors import BITS
from .report_projection import CUT


TERMS = ('anchor', 'motion', 'report')
SUBSETS = tuple('_'.join(k for j, k in enumerate(TERMS) if s & (1 << j)) or 'none' for s in range(8))


def separate(a, b, c, d, masks, focal):
    """Four optical points per packet, original mask per four scheduled packets."""
    if (masks.ndim != 2 or masks.dtype != np.uint8 or not masks.size or np.any(masks > 15)
            or not np.isfinite(focal) or focal <= 0):
        raise ValueError('bad window mask or focal length')
    keep = (masks[..., None] & [1, 2, 4, 8]) > 0
    points = []
    for uv in (a, b, c, d):
        if uv.shape != (*keep.shape, 2) or not np.isfinite(uv[keep]).all():
            raise ValueError('missing a projected point on matched support')
        points.append(np.where(keep[..., None], uv, 0.))
    scale = np.where(BITS[masks] >= 2, 1000./focal/np.maximum(BITS[masks], 1), np.nan)
    return np.diff(np.stack(points), axis=0).sum(axis=-2)*scale[None, ..., None]


def subsets(terms):
    """The empty set has zero score on usable windows only."""
    if (terms.ndim < 3 or terms.shape[0] != 3 or terms.shape[-1] != 2
            or np.any(np.isinf(terms)) or np.any(np.isnan(terms) != np.isnan(terms[:1, ..., :1]))):
        raise ValueError('inconsistent signed components')
    coefficients = ((np.arange(8)[:, None] & [1, 2, 4]) != 0).astype(float)
    return np.einsum('ij,j...k->i...k', coefficients, terms)


def paired(original, other, groups, seeds):
    """Equal-passage mean over the scheduled denominator and deletion sensitivity."""
    if (not original.size or original.ndim < 1 or groups.ndim != 1 or other.shape != original.shape
            or other.shape[0] != len(groups) or groups.shape != seeds.shape
            or original.dtype.kind != 'b' or other.dtype.kind != 'b'):
        raise ValueError('unmatched groups')
    diff = other.astype(int)-original.astype(int)
    rates, aircraft = [], []
    labels = np.unique(groups)
    for k in labels:
        ids = np.unique(seeds[groups == k])
        if len(ids) != 1:
            raise ValueError('passage spans seeds')
        rates.append(100.*diff[groups == k].mean())
        aircraft.append(ids[0])
    x = np.asarray(rates)
    out = dict(passages=len(x), higher=int((x > 0).sum()), lower=int((x < 0).sum()),
               tied=int((x == 0).sum()), equal_pp=round(float(x.mean()), 6))
    for label, group in [('passage', labels), ('seed', np.array(aircraft))]:
        if len(np.unique(group)) < 2:
            raise ValueError('need multiple groups')
        estimate = [x[group != i].mean() for i in np.unique(group)]
        out['omit_'+label+'_low_pp'] = round(float(min(estimate)), 6)
        out['omit_'+label+'_high_pp'] = round(float(max(estimate)), 6)
    return out


def summarize(profile, clock, records, groups, seeds):
    terms = np.stack([r['terms'] for r in records], axis=1)
    valid = np.isfinite(terms[0, ..., 0])
    outside = np.stack([r['outside'] for r in records])
    if not valid.any() or outside.shape != valid.shape or outside.dtype != np.uint8 or np.any(outside > 15):
        raise ValueError('empty panel or invalid epoch visibility')
    vectors = subsets(terms)
    scores = np.linalg.norm(vectors, axis=-1)
    calls = scores >= CUT
    original = calls[7]
    common = original & calls[6]
    individual = calls[1].astype(int)+2*calls[2]+4*calls[4]
    squared = (scores[:, valid]**2).mean(axis=-1)
    cross = {}
    for pair, j, k in ((3, 0, 1), (5, 0, 2), (6, 1, 2)):
        cross[pair] = 2.*(terms[j, valid]*terms[k, valid]).sum(axis=-1).mean()
    np.testing.assert_allclose(squared[7], sum(squared[[1, 2, 4]])+sum(cross.values()), rtol=1e-12)
    total = original.size
    n = int(valid.sum())
    for i, label in enumerate(SUBSETS):
        now = calls[i]
        change = int(now.sum())-int(original.sum())
        yield dict(profile=profile, clock=clock, subset=label, scheduled=total, usable=n,
                   outside_pairs=int(BITS[outside].sum()), outside_usable=int(BITS[outside[valid]].sum()),
                   warnings=int(now.sum()), retained=int((now & original).sum()),
                   lost=int((original & ~now).sum()), gained=int((now & ~original).sum()),
                   scheduled_pct=round(100.*int(now.sum())/total, 6), usable_pct=round(100.*int(now.sum())/n, 6),
                   scheduled_pp=round(100.*change/total, 6), usable_pp=round(100.*change/n, 6),
                   mean_squared=round(float(squared[i]), 9),
                   twice_dot=round(float(cross[i]), 9) if i in cross else None,
                   original_pattern=int((original & (individual == i)).sum()),
                   common_pattern=int((common & (individual == i)).sum()),
                   **paired(original, now, groups, seeds))
