"""Scheduled 1 Hz displacement ramps. Keep the crossing marker out of the estimator."""
import numpy as np

from .rolling_evidence import N, WINDOW

SEED = 465092
STARTS = (5, 6)
AGES_MS = (0, 250, 500, 850)
RATES = (5, 10, 15)
LIMITS = (-40, -25, -15, 15, 25, 40)
POLICIES = {'consecutive': (2,2), 'two_of_three': (2,3), 'three_of_four': (3,4)}


def ramps(start):
    if start not in STARTS:
        raise ValueError('bad first change')
    yield 0, 0, np.zeros(N)
    steps = np.maximum(0, np.arange(N) - start + 1)
    for rate in RATES:
        for limit in LIMITS:
            yield rate, limit, np.sign(limit) * np.minimum(abs(limit), steps * rate)


def cluster(kept, quantiles):
    """Concentrate losses into one nonwrapping burst with unchanged count per draw."""
    if (kept.ndim != 2 or kept.shape[1] != N or kept.dtype != np.bool_
            or quantiles.shape != (len(kept),) or not np.all((quantiles >= 0) & (quantiles < 1))):
        raise ValueError('invalid loss inputs')
    n = (~kept).sum(1)
    first = ((N + 1 - n) * quantiles).astype(int)
    j = np.arange(N)[None,:]
    return (j < first[:,None]) | (j >= (first+n)[:,None])


def measure(output, receipts, start, shift):
    """Score alarms from ramp start and responses from the first displaced report >=20 m."""
    if (start not in STARTS or shift.shape != (N,) or receipts.shape != (len(output),N)
            or output.shape != (len(output), N-WINDOW+1) or not np.isin(output, [-1,0,1,2,3]).all()
            or not np.isfinite(receipts).all() or (np.diff(receipts,axis=1)<=0).any()
            or not np.isfinite(shift).all() or np.any(shift[:start] != 0)
            or np.any(np.diff(np.abs(shift)) < 0) or np.any(shift * shift[-1] < 0)):
        raise ValueError('invalid decisions, timestamps or ramp')
    crossing = np.flatnonzero(np.abs(shift) >= 20)
    boundary = int(crossing[0]) if crossing.size else N
    x = output[:, start-WINDOW+1:]
    before = x[:, :boundary-start]
    alarm = (np.abs(before) == 1).any(1)
    early = before.shape[1]
    out = dict(histories=len(x), inside_slots=early, premature=int(alarm.sum()),
               inside_confirmed=int((before == 0).any(1).sum()),
               inside_silent=int((before > 1).all(1).sum()),
               after_slots=N-boundary, crossing_j=None, hit=None, missed=None, opposite=None,
               inside_after=None, clean_hit=None, silent=None, within3=None,
               within3_clean=None, conditional_p50_s=None, conditional_p90_s=None)
    if not crossing.size:
        return out
    target = int(np.sign(shift[-1]))
    after = x[:, early:]
    correct = after == target
    hit = correct.any(1)
    wrong = (after == -target).any(1)
    inside = (after == 0).any(1)
    clean = hit & ~(wrong | inside | alarm)
    first_three = correct[:,:3].any(1)
    delay = receipts[:,boundary:][hit, correct[hit].argmax(1)] - receipts[hit,boundary] + .05
    out.update(crossing_j=boundary, hit=int(hit.sum()), missed=int((~hit).sum()),
               opposite=int(wrong.sum()), inside_after=int(inside.sum()), clean_hit=int(clean.sum()),
               silent=int((after > 1).all(1).sum()), within3=int(first_three.sum()),
               within3_clean=int((first_three & clean).sum()),
               conditional_p50_s=round(float(np.median(delay)),5) if len(delay) else None,
               conditional_p90_s=round(float(np.quantile(delay,.9)),5) if len(delay) else None)
    return out
