"""Reproduce the effect of conditioning first-warning distances on the paired control."""
from collections import Counter
from fractions import Fraction

from . import projection_normal_reference as base
from . import projection_vector_schedule as schedule
from .projection_vector_first import frequency, read


TABLE = 'projection_normal_control'
KEYS = ('row', 'stream', 'first', 'order', 'prefix', 'shift_error', 'report_error')
ARMS = ('forward', 'right')
RULES = ('all', 'before', 'observed')
TARGETS = ('shift', 'report')


def require(ok):
    if not ok:
        raise ValueError('inconsistent paired control and first-warning distances')


def classify(control, displaced):
    """The full order is descriptive. In the before rule a future warning equals absence."""
    require(len(displaced) == len(control) == 3 and 'W' in displaced)
    require(set(control+displaced) <= set('XSQW'))
    require(control.replace('Q', 'W') == displaced.replace('Q', 'W'))
    j, i = displaced.index('W'), control.find('W')
    order = 'absent' if i < 0 else 'earlier' if i < j else 'same' if i == j else 'later'
    coverage = 'gap' if set(control[:j]) & set('XS') else 'full'
    return str(6+4*j), order, coverage


def samples(order, coverage):
    require(order in schedule.ORDER and coverage in ('full', 'gap'))
    if order in ('earlier', 'same'):
        return RULES[:1]
    return RULES if coverage == 'full' else RULES[:2]


def expected():
    # The two original public margins alone cannot determine their joint frequencies.
    by_order, by_error = Counter(), Counter()
    for r in read(schedule.TABLE):
        schedule.validate(tuple(r[k] for k in schedule.KEYS))
        for arm in ARMS:
            if 'W' in r[arm]:
                by_order[arm, *classify(r['control'], r[arm])] += frequency(r['encounters'])
    rows = read(base.TABLE)
    _, groups = base.summarize(rows)
    for r in rows:
        if r['stream'] in ARMS and r['first'].isdigit():
            by_error[r['row'], r['stream'], r['first'], r['shift_error'], r['report_error']] += frequency(r['encounters'])
    return by_order, by_error, groups


def summarize(rows):
    by_order, by_error, ref = expected()
    groups = [{a: Counter({k: p[a][k] for k in ('scheduled', 'quiet', 'unusable')})
               for a in ARMS} for p in ref]
    order, errors, seen = Counter(), Counter(), set()
    for r in rows:
        require(set(r) == {*KEYS, 'encounters'})
        key = tuple(str(r[k]) for k in KEYS)
        label, arm, t, when, coverage, s, e = key
        i, n = frequency(label)-1, frequency(r['encounters'])
        require(0 <= i < len(groups) and arm in ARMS and n > 0 and key not in seen)
        seen.add(key)
        require(key[1:5] in by_order and (label, arm, t, s, e) in by_error)
        order[key[1:5]] += n
        errors[label, arm, t, s, e] += n
        c = groups[i][arm]
        c[when] += n
        for rule in samples(when, coverage):
            c[rule] += n
            for target, code in zip(TARGETS, (s, e), strict=True):
                c[rule, target, 'within'] += n*(abs(int(code)) <= 1)
                c[rule, target, 'tail'] += n*(abs(int(code)) == 4)
    require(order == by_order and errors == by_error)
    for p, g in zip(ref, groups, strict=True):
        for arm, c in g.items():
            require(c['all'] == p[arm]['warn'] == sum(c[k] for k in schedule.ORDER))
            require(c['scheduled'] == c['all']+c['quiet']+c['unusable'])
            require(c['before'] == c['later']+c['absent'])
            for target in TARGETS:
                require(c['all', target, 'within'] == p[arm][target+'_error', 'within'])
                for a, b in zip(RULES, RULES[1:]):
                    lost = [c[a, target, k]-c[b, target, k] for k in ('within', 'tail')]
                    require(min(lost) >= 0 and sum(lost) <= c[a]-c[b])
    return {arm: sum((g[arm] for g in groups), Counter()) for arm in ARMS}, groups


def percent(n, d):
    return Fraction(100*n, d) if d else None


def metrics(c, rule, target):
    require(rule in RULES and target in TARGETS)
    n = c[rule, target, 'within']
    lost = c['all', target, 'within']-n
    return (c[rule], n, c[rule, target, 'tail'], percent(n, c[rule]), percent(n, c['scheduled']),
            lost, percent(-lost, c['scheduled']))


def omission_range(groups, arm, rule, target):
    omitted = []
    for i in range(len(groups)):
        c = sum((g[arm] for j, g in enumerate(groups) if j != i), Counter())
        value = metrics(c, rule, target)[-1]
        if value is not None:
            omitted.append(value)
    return (min(omitted), max(omitted)) if omitted else (None, None)


def display(x):
    return 'undefined' if x is None else f'{float(x):.2f}'


def report(rows):
    totals, groups = summarize(rows)
    for arm, c in totals.items():
        fields = ('scheduled', 'unusable', 'quiet', *schedule.ORDER)
        print(arm, {k: c[k] for k in fields})
        print('target, rule, warnings, within 5 m, above 25 m, per warning %, per scheduled %, discarded, '
              'scheduled change and omission range (points)')
        for target in TARGETS:
            for rule in RULES:
                n, k, tail, a, b, lost, delta = metrics(c, rule, target)
                lo, hi = omission_range(groups, arm, rule, target)
                print(target, rule, n, k, tail, display(a), display(b), lost, display(delta), display(lo), display(hi))


if __name__ == '__main__':
    report(read(TABLE))
