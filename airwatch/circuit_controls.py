"""Analytical negative controls for report continuity over complete simulated traffic circuits.

No camera inputs or receiver recordings. The scanner sees only ENU position,
nominal rate, validity and measurement time. Phase is joined after decisions.
"""
from collections import Counter

import numpy as np

from flight import sample
from .gap_evidence import GapScan,Packet,limits
from .prior_scatter import PriorScatter,adjusted
from .reserve_protocol import identifier


CONDITIONS = ('matched','missing','clock_step','time_jitter','short_memory','larger_noise','invalid_fix')
PHASES = ('lineup','rotation','liftoff','crosswind','downwind','base','final','flare',
          'touchdown','slow','exit')
WARMUP = 12


def controls(fleet,actor,hz,seed,condition):
    """One full circuit per example. Vary only one factor from matched noise."""
    if condition not in CONDITIONS or hz not in (1,2,5,10):
        raise ValueError('unsupported condition or rate')
    period = fleet.info[actor]['period']
    rng = np.random.default_rng(int(identifier(['circuits839',actor,hz,seed])[:12],16))
    ticks = np.arange(-WARMUP*hz,period*hz)
    times = (ticks+.22+rng.uniform(-.065,.065,len(ticks)))/hz
    innovations = rng.normal(size=(len(times),3))
    lost = rng.random(len(times))<.15
    # A timestamp error changes which point is reported. It is different
    # from transport delay with a correct timestamp, which is tested separately.
    shifts = np.zeros(len(times))
    if condition=='clock_step':
        shifts[(times%60)>=30] = -.2
    elif condition=='time_jitter':
        shifts = np.clip(rng.normal(0.,.04,len(times)),-.12,.12)
    coords = sample(fleet.tracks[actor],times+shifts)[:,:3]
    rho = .4 if condition=='short_memory' else .9
    sigma = 6. if condition=='larger_noise' else 3.
    corr = rho**(np.diff(times)/.2)
    innovations[1:] *= np.sqrt(1.-corr**2)[:,None]
    for j,r in enumerate(corr,1):
        innovations[j] += r*innovations[j-1]
    coords += sigma*innovations
    for t,xyz,skip in zip(times,coords,lost,strict=True):
        if condition=='missing' and skip:
            continue
        invalid = condition=='invalid_fix' and 30<=t%60<34
        yield Packet(float(t),float(t),None if invalid else xyz)


def phase(info,t):
    """The phase names label intervals beginning at each recorded event."""
    return next(k for k in reversed(PHASES) if info['events'][k]<=t%info['period'])


def evaluate(packets,info,hz,orders=(1,2)):
    """Count distinct local peaks, including repeats, per observed wall-clock hour.

    Sparse scans have less exposure to high scores. Include eligible decision
    counts beside time-based rates and never pool overlapping detector arms.
    """
    detectors = {m:GapScan(hz,m) for m in orders}
    scale = PriorScatter(hz)
    totals = {(m,g):Counter() for m in orders for g in limits(hz)}
    examples = {k:[] for k in totals}
    phases = {k:Counter() for k in totals}
    valid = invalid = 0
    for p in packets:
        prior = scale.push(p)
        scored = 0<=p.available<info['period']
        if scored:
            valid += int(p.point is not None)
            invalid += int(p.point is None)
        for m,detector in detectors.items():
            e = detector.push(p)
            if not scored or e is None:
                continue
            for budget in e['budgets']:
                k = m,budget
                row = totals[k]
                row['tested'] += 1
                row['calibrated'] += int(prior is not None)
                if not e['peak']:
                    continue
                row['raw'] += 1
                if not e['time_guarded']:
                    continue
                row['alarms'] += 1
                score = adjusted(e,prior)
                row['adjusted'] += int(score>=5.)
                row['cold_alarms'] += int(prior is None)
                label = phase(info,e['onset_s'])
                phases[k][label] += 1
                # Bound the audit examples even under severe model mismatch.
                if len(examples[k])<3:
                    examples[k].append(dict(decision_s=e['decision_s'],onset_s=e['onset_s'],
                                            phase=label,bracket_s=e['bracket_s'],score=e['score'],
                                            min_step_m=e['min_step_m'],time_score=e['time_score'],
                                            prior=prior,adjusted_score=score))
    return [dict(order=m,budget=g,seconds=info['period'],valid=valid,invalid=invalid,
                 tested=row['tested'],raw=row['raw'],alarms=row['alarms'],
                 calibrated=row['calibrated'],adjusted=row['adjusted'],cold_alarms=row['cold_alarms'],
                 phases=dict(phases[m,g]),examples=examples[m,g])
            for (m,g),row in totals.items()]
