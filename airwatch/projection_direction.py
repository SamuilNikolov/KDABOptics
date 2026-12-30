"""Event counts for one translation direction shared by a full recording."""
import numpy as np

from .report_projection import CUT as THRESHOLD


RADIUS = 1.
COUNTS = ('total', 'retained', 'introduced')
CIRCLE = 2*np.pi
CARDINALS = np.arange(4)*np.pi/2


def directions(vectors):
    """Cover every boundary and one point of every open arc, including wraparound."""
    if vectors.ndim != 2 or vectors.shape[1] != 2 or not np.isfinite(vectors).all():
        raise ValueError('expected finite scaled residuals')
    length = np.linalg.norm(vectors, axis=1)
    near = abs(length-THRESHOLD) <= RADIUS
    phase = np.arctan2(vectors[near, 1], vectors[near, 0])
    r = length[near]
    offset = np.arccos(np.clip((THRESHOLD**2-RADIUS**2-r*r)/(2*r*RADIUS), -1., 1.))
    limits = np.sort(np.r_[phase-offset, phase+offset, CARDINALS] % CIRCLE)
    # Merge equivalent representations of a crossing shared with a cardinal or a tangent.
    limits = limits[np.r_[True, np.diff(limits) > 1e-12]]
    if CIRCLE-limits[-1] < 1e-12:
        limits = limits[:-1]
    widths = np.diff(np.r_[limits, CIRCLE])
    if widths.min() < 1e-9:
        raise ValueError('unresolved adjacent angular crossings')
    return np.column_stack((limits, limits+.5*widths)).ravel()


def sweep(control, treatment=None):
    """The caller supplies matched, usable vectors. Controls alone use the warning endpoint."""
    if treatment is not None and treatment.shape != control.shape:
        raise ValueError('unpaired controls')
    angles = directions(control if treatment is None else np.vstack([control, treatment]))
    shift = RADIUS*np.column_stack((np.cos(angles), np.sin(angles)))

    def decisions(x):
        baseline = np.linalg.norm(x, axis=1) >= THRESHOLD
        gap = np.linalg.norm(x[None]+shift[:, None], axis=-1)-THRESHOLD
        # The inclusive threshold matters at a crossing. Never round an open arc.
        if np.any(np.abs(gap[1::2]) < 1e-12):
            raise ValueError('unresolved open interval')
        gap[::2] = np.where(np.abs(gap[::2]) < 1e-12, 0., gap[::2])
        return baseline, gap >= 0

    original, event = decisions(control)
    if treatment is not None:
        before, now = decisions(treatment)
        original = before & ~original
        event = now & ~event
    kept = (event & original).sum(axis=1)
    added = (event & ~original).sum(axis=1)
    stable = event.all(axis=0)
    # A separate closed-form check of the intersection, including tangencies.
    x = np.linalg.norm(control, axis=1)
    invariant = x >= THRESHOLD+RADIUS
    if treatment is not None:
        invariant = (x < THRESHOLD-RADIUS) & (np.linalg.norm(treatment, axis=1) >= THRESHOLD+RADIUS)
    if not np.array_equal(stable, invariant):
        raise ValueError('inconsistent crossing count')
    return dict(angles=angles, original=int(original.sum()), stable=int(stable.sum()),
                total=kept+added, retained=kept, introduced=added)


def summarize(profile, clock, arm, groups, records):
    """Independent directions across recordings. Optimize each column separately."""
    group = np.asarray(groups)
    labels = np.unique(group)
    if len(labels) < 2 or group.shape != (len(records),):
        raise ValueError('need at least two passages and one group per recording')
    n = np.array([len(r['valid']) for r in records])
    if np.any(n <= 0):
        raise ValueError('empty schedule')
    base = dict(profile=profile, clock=clock, axis=arm[0], shift_m=arm[1],
                endpoint='new' if arm[1] else 'warning', passages=len(labels),
                recordings=len(records), scheduled=int(n.sum()),
                support=sum(int(r['valid'].sum()) for r in records),
                original=sum(r['original'] for r in records),
                invariant=sum(r['stable'] for r in records))
    indices = [np.abs(r['angles'][:, None]-CARDINALS).argmin(axis=0) for r in records]
    for key in COUNTS:
        count = np.stack([r[key][idx] for r, idx in zip(records, indices, strict=True)])
        item = dict(base, count=key, **dict(zip(('right', 'down', 'left', 'up'),
                                               count.sum(axis=0).tolist(), strict=True)))
        for name, fn in [('min', np.min), ('max', np.max)]:
            values = np.array([fn(r[key]) for r in records])
            rates = np.array([100.*values[group == g].sum()/n[group == g].sum() for g in labels])
            omit = (rates.sum()-rates)/(len(labels)-1)
            item[name] = int(values.sum())
            for field, val in [('equal', rates.mean()), ('omit_low', omit.min()), ('omit_high', omit.max())]:
                item[name+'_'+field+'_pct'] = round(float(val), 6)
        yield item
