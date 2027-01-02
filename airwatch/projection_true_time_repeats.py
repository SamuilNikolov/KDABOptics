"""Audit published repeat statistics, earlier marginal counts and original joint counts."""
from itertools import product
from math import isfinite

from .projection_true_time_joint import JOINT, ROOT, STATES, check, read


TABLE = ROOT/'projection_true_time_repeats.csv'
AXES = ('control', 'along', 'right')
RULES = ('estimated', 'exact')
AGES = ('shared', 'late100')
STAT = ('original', 'average', 'sd', 'low', 'high', 'mcse')
SIGNS = ('lower', 'tied', 'higher')
RATES = ('pooled_pp', 'equal_pp', 'scheduled_pp')


def ensure(condition):
    if not condition:
        raise ValueError('inconsistent aggregate timing statistics')


def validate_row(r):
    ensure(r['repeats'] == '64' and r['scheduled'] == '15840')
    data = {field: float(r[field]) for field in STAT}
    data.update({field: int(r[field]) for field in SIGNS})
    ensure(all(map(isfinite, data.values())))
    mu, sd, lo, hi = (data[k] for k in ('average', 'sd', 'low', 'high'))
    ensure(lo <= mu <= hi and sd >= 0 and abs(sd/8-data['mcse']) < 6e-9)
    ensure((lo == hi) == (sd == 0))
    lower, tied, higher = (data[k] for k in SIGNS)
    ensure(min(lower, tied, higher) >= 0 and lower+tied+higher == 64)
    ensure(bool(lower) == (lo < 0) and bool(higher) == (hi > 0))
    if lo > 0 or hi < 0:
        ensure(tied == 0)
    if lo == 0 or hi == 0:
        ensure(tied > 0)
    if r['measure'] not in RATES:
        ensure(all(x.is_integer() for x in (lo, hi, data['original'], 64*mu)))
        ensure(hi <= 31680 and lo >= -31680)
        if r['measure'] not in ('estimated_change', 'exact_change', 'difference'):
            ensure(0 <= lo <= hi <= 15840 and 0 <= data['original'] <= 15840)
        # Given integer counts and their mean, the sum of squares is an integer.
        ss = 63*sd**2 + 64*mu**2
        ensure(abs(ss-round(ss)) <= 1.e-5 + 6.4e-7*sd)
    return data


def verify(rows):
    measures = {'matched', 'difference', *RATES}
    measures.update('_'.join(x) for x in product(('usable', 'event'), RULES, AGES))
    measures.update('_'.join(x) for x in product(STATES, repeat=2))
    measures.update('_'.join(x) for x in product(RULES, ('before', 'after', 'gained', 'lost', 'change')))
    result = {(r['axis'], r['measure']): validate_row(r) for r in rows}
    ensure(len(rows) == len(result) and set(result) == set(product(AXES, measures)))
    joint = check(read(JOINT))
    timing = {(r['axis'], r['clock']): r for r in read(ROOT/'projection_true_time.csv')
              if int(r['shift_m']) >= 0}
    earlier = {(r['axis'], r['clock'], r['endpoint']): r for r in read(ROOT/'projection_repeats.csv')
               if r['scale'] == 'count'}
    paired = {r['axis']: r for r in read(ROOT/'projection_true_time_age.csv')
              if int(r['shift_m']) >= 0 and (r['scope'] == 'quiet' or r['axis'] == 'control')}
    for axis in AXES:
        numbers = {k: result[axis,k] for k in measures}
        if axis != 'control':
            ensure(numbers['matched'] == result['control', 'quiet_quiet'])
        for what, old, target in [('usable', 'window_support', 'eligible'), ('event', 'window_event', 'event')]:
            for age in AGES:
                r = earlier[axis, age, old]
                for rule in RULES:
                    data = numbers['_'.join((what,rule,age))]
                    ensure(data['original'] == int(timing[axis,age][rule+'_'+target]))
                    if rule == 'estimated':
                        ensure(all(data[k] == float(r[k]) for k in STAT))
        for x, y in product(STATES, repeat=2):
            shift = 0 if axis == 'control' else 25
            ensure(numbers[x+'_'+y]['original'] == joint[axis, shift, x, y])
        for key in ('original', 'average'):
            v = {field: item[key] for field,item in numbers.items()}
            ensure(v['matched'] == sum(v[x+'_'+y] for x,y in product(STATES, repeat=2)))
            for rule in RULES:
                frequencies = {x: sum(v[x+'_'+y if rule == 'estimated' else y+'_'+x] for y in STATES)
                               for x in STATES}
                for field, event in [('before', 'lost'), ('after', 'gained'), ('lost', 'lost'), ('gained', 'gained')]:
                    extra = frequencies['persistent'] if field in ('before','after') else 0
                    ensure(v[rule+'_'+field] == frequencies[event]+extra)
                ensure(v[rule+'_change'] == frequencies['gained']-frequencies['lost'])
                for age, field in zip(AGES, ('before', 'after')):
                    ensure(v['matched'] <= v['_'.join(('usable',rule,age))])
                    ensure(v[rule+'_'+field] <= v['_'.join(('event',rule,age))])
            ensure(v['difference'] == v['exact_change']-v['estimated_change'])
        for rate in ('pooled_pp', 'equal_pp'):
            ensure(abs(numbers[rate]['original']-float(paired[axis][rate])) <= 5.1e-7)
        for k in STAT:
            ensure(abs(numbers['scheduled_pp'][k]-100*numbers['difference'][k]/15840) < 5.1e-9)
        for k in SIGNS:
            ensure(numbers['difference'][k] == numbers['pooled_pp'][k] == numbers['scheduled_pp'][k])
    return result


if __name__ == '__main__':
    print('Checked', len(verify(read(TABLE))), 'aggregate rows against original and repeated comparisons.')
