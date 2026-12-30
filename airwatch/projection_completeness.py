"""Compare measured and reference warnings with complete and partial optical support."""
import numpy as np

from .projection_support import REASONS, USABLE


def partition(reason, measured, reference, flagged):
    if (reason.ndim != 3 or reason.shape[-1] != 3 or not reason.size
            or any(x.shape != reason.shape or x.dtype != np.uint8
                   for x in (reason, measured, reference, flagged))
            or reason.max() > USABLE or flagged.max() > 1
            or np.any((flagged == 1) & (reason != USABLE))
            or any(x.max() > 2 or np.any((x != 0) != (reason == USABLE))
                   for x in (measured, reference))):
        raise ValueError('incompatible unshifted histories')
    seen = (reason == USABLE).sum(-1)
    first = reason.min(-1)
    mixed = ((reason != USABLE) & (reason != first[..., None])).any(-1)
    yield 'complete', 'all', seen == 3
    for name, keep in [('partial', (seen > 0) & (seen < 3)), ('none', seen == 0)]:
        yield name, 'all', keep
        for i, stage in enumerate(REASONS[:USABLE]):
            yield name, stage, keep & (first == i) & ~mixed
        yield name, 'mixed', keep & mixed


def rounded(value):
    return None if value is None else round(float(value), 6)


def sensitivity(warn, partial, complete, groups, seeds):
    # Compute group counts once, before forming omission ratios.
    p, c = partial.sum(1), complete.sum(1)
    a, b = (partial & warn).sum(1), (complete & warn).sum(1)

    def difference(keep):
        if not p[keep].sum() or not c[keep].sum():
            return None
        return 100*(a[keep].sum()/p[keep].sum()-b[keep].sum()/c[keep].sum())

    common = (p > 0) & (c > 0)
    delta = (a*c-b*p)[common]
    diff = 100*delta/(p*c)[common]
    row = dict(gap_pp=rounded(difference(slice(None))), shared_recordings=int(common.sum()),
               equal_recording_pp=rounded(diff.mean()) if len(diff) else None,
               positive=int((delta > 0).sum()), tied=int((delta == 0).sum()), negative=int((delta < 0).sum()))
    for name, ids in [('recording', np.arange(len(groups))), ('passage', groups), ('seed', seeds)]:
        levels = np.unique(ids)
        gaps = [v for level in levels if (v := difference(ids != level)) is not None]
        row[name+'_omissions'] = len(gaps)
        row[name+'_low_pp'] = rounded(min(gaps, default=None))
        row[name+'_high_pp'] = rounded(max(gaps, default=None))
    return row


def summarize(profile, clock, groups, seeds, reason, measured, reference, flagged):
    if groups.shape != (len(reason),) or seeds.shape != groups.shape:
        raise ValueError('missing recording metadata')
    strata = {(k, r): s for k, r, s in partition(reason, measured, reference, flagged)}
    observed = (measured != 0).any(-1)
    a, b, f = (measured == 2).any(-1), (reference == 2).any(-1), flagged.any(-1)
    transitions = dict(measured=a, reference=b, removed=a & ~b, introduced=b & ~a,
                       both=a & b, neither=observed & ~a & ~b)
    contrast = {}
    for key in ('measured', 'reference'):
        stats = sensitivity(transitions[key], strata['partial', 'all'], strata['complete', 'all'],
                            groups, seeds)
        contrast.update({key+'_'+k: v for k, v in stats.items()})
    rows = []
    for (name, stage), keep in strata.items():
        n = int(keep.sum())
        row = dict(profile=profile, clock=clock, support=name, stage=stage, histories=n,
                   recordings=int(keep.any(1).sum()), passages=len(set(groups[keep.any(1)])),
                   flagged=int((keep & f).sum()))
        for key, mask in transitions.items():
            row[key] = int((keep & mask).sum())
            row['flagged_'+key] = int((keep & f & mask).sum())
            if key in ('measured', 'reference'):
                counts = (keep & mask).sum(1)
                row[key+'_pct'] = rounded(100*row[key]/n) if n and name != 'none' else None
                row[key+'_max_recording'] = int(counts.max())
                row[key+'_max_passage'] = max(int(counts[groups == g].sum()) for g in np.unique(groups))
        for key, val in [('usable', measured > 0), ('measured', measured == 2),
                         ('reference', reference == 2), ('flagged', flagged == 1)]:
            row['blocks_'+key] = int(val[keep].sum())
        row.update({k: v if (name, stage) == ('partial', 'all') else None for k, v in contrast.items()})
        rows.append(row)
    return rows
