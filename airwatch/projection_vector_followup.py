"""Count updated lateral fits after a first warning without conditioning on completion."""
from collections import Counter
from fractions import Fraction
from typing import NamedTuple

from . import projection_vector_reversal as prior
from .projection_vector_first import frequency, read


TABLE = 'projection_vector_followup'
DELAYS = (0, 4, 8)
SIGNS = 'BRLU'


class Check(NamedTuple):
    state: str
    sign: str = '-'
    control: bool | None = None
    pairs: str = '-'


def require(ok):
    if not ok:
        raise ValueError('inconsistent follow-up after lateral warning')


def verify_timing(control, right, left):
    """Check history equivalence only where needed for the common follow-up clock."""
    for code in (control, right, left):
        require(isinstance(code, str) and len(code) == 3 and set(code) <= set('XSQW'))
    require(control.replace('Q', 'W') == right == left.replace('Q', 'W'))
    require(right.find('W') == left.find('W'))


def evaluate(control, course, delay):
    """Classify a scheduled update. Ignore all outcomes after the requested cutoff.

    X and S mean zero and one pair. Q and W distinguish quiet and warned
    controls. The trigger in both displaced copies was the first Q or W slot
    of the control. Later updates do not require another warning.
    A course entry is the outcome of fitting all pairs to that point.
    """
    require(type(delay) is int and delay in DELAYS)
    require(isinstance(control, str) and isinstance(course, str) and len(control) == len(course) == 3)
    start = None
    for i, (window, sign) in enumerate(zip(control, course, strict=True)):
        require(window in 'XSQW')
        if start is None:
            if window in 'XS':
                require(sign == '-')
                continue
            start = i
        require(sign in SIGNS)
        if i > start and window == 'X':
            require(sign == course[i-1])
        if i == start + delay//4:
            pairs = {'S': 'one', 'X': 'none'}.get(window, 'multiple')
            if pairs == 'none':
                state = 'held' if sign != 'U' else 'unavailable'
            else:
                state = 'updated' if sign != 'U' else 'unavailable'
            return Check(state, sign, 'W' in control[:i+1], pairs)
    return Check('no_trigger' if start is None else 'past_end')


KEYS = ('row', 'control', 'left', 'course')


def observations(control, path):
    checks = [evaluate(control, path, d) for d in DELAYS]
    for i, v in enumerate(checks):
        c = Counter(n=1)
        c[v.state] += 1
        if v.state in ('updated', 'held', 'unavailable'):
            c['due'] += 1
            c['control_due'] += int(v.control)
            c['pairs', v.pairs] += 1
        if v.state == 'updated':
            both = int(v.sign == 'B')
            c['both'] += both
            c['control'] += int(v.control)
            c['control_both'] += both*int(v.control)
            c['right'] += int(v.sign in 'BR')
            c['left'] += int(v.sign in 'BL')
            c['updated', v.pairs] += 1
            c['both', v.pairs] += both
            if checks[0].state == 'updated':
                initial = int(checks[0].sign == 'B')
                c['initial'] += initial
                c['gain'] += both*(1-initial)
                c['loss'] += (1-both)*initial
            else:
                c['new_fit'] += 1
                c['new_both'] += both
        elif v.state == 'held':
            c['held_both'] += int(v.sign == 'B')
        if v.state != 'updated' and checks[0].sign == 'B':
            c['lost_coverage'] += 1
        yield DELAYS[i], c


def crosscheck(previous, schedule):
    """Match complete paths and first signs on partial histories to earlier frequencies."""
    rows = read(prior.TABLE)
    prior.summarize(rows)
    expected = Counter()
    for r in rows:
        key = (frequency(r['row']), r['coverage'], int(r['control_warn']), r['first'], r['course'])
        expected[key] += frequency(r['encounters'])
    require(expected == previous)
    support = Counter()
    for r in read(prior.schedule.TABLE):
        sign = r['right_fit'][0]
        support[r['control'], sign] += frequency(r['encounters'])
    require(support == schedule)


def summarize(rows):
    groups = [{d: Counter() for d in DELAYS} for _ in range(9)]
    seen = set()
    previous, schedule = Counter(), Counter()
    different = Counter()
    for r in rows:
        require(set(r) == {*KEYS, 'encounters'})
        row, code, left, signs = (r[f] for f in KEYS)
        i, n = frequency(row), frequency(r['encounters'])
        verify_timing(code, code.replace('Q', 'W'), left)
        key = i, code, left, signs
        require(1 <= i <= len(groups) and n > 0 and key not in seen)
        seen.add(key)
        for t, (a, b) in enumerate(zip(code, left, strict=True)):
            if b == 'Q':
                require(a == 'W')
                different[t] += n
        for delay, c in observations(code, signs):
            prior.weighted(groups[i-1][delay], c, n)
        k = len(code)-code.count('X')-code.count('S')
        coverage = 'full' if k == 3 else 'partial' if k else 'empty'
        first = signs.lstrip('-')
        start = prior.TIMES[len(signs)-len(first)] if k else 'unusable'
        path = signs if k == 3 else first[0] if k else '-'
        previous[i, coverage, int('W' in code), start, path] += n
        sign = dict(B='C', R='C', L='I', U='U')[first[0]] if k else '-'
        schedule[code, sign] += n
    crosscheck(previous, schedule)
    counts = {r['shift_m']: r for r in read('report_projection')
              if (r['profile'], r['clock'], r['axis']) == ('guarded', 'shared', 'right')}
    require(different == Counter({1: int(counts['-25']['lost_alerts'])}))
    require(sum(different.values()) == int(counts['25']['warnings'])-int(counts['-25']['warnings']))
    total = {d: sum((g[d] for g in groups), Counter()) for d in DELAYS}
    for panel in [total, *groups]:
        for d in DELAYS:
            c = panel[d]
            require(c['n'] == c['no_trigger']+c['past_end']+c['due'])
            require(c['due'] == c['held']+c['updated']+c['unavailable'])
            require(c['updated']+c['both'] == c['right']+c['left'])
            require(c['both'] == c['initial']+c['gain']-c['loss']+c['new_both'])
            require(c['initial']+c['lost_coverage'] == panel[0]['both'])
    return total, groups


def sensitivity(groups):
    n = [g[0]['n'] for g in groups]
    gain = [g[8]['both']-g[0]['both'] for g in groups]
    individual = [Fraction(100*a, b) for a, b in zip(gain, n, strict=True)]
    left = [Fraction(100*(sum(gain)-a), sum(n)-b) for a, b in zip(gain, n, strict=True)]
    return (Fraction(100*sum(gain), sum(n)), sum(individual)/len(groups),
            min(left), max(left), sum(x > 0 for x in individual))


def rate(good, size):
    return f'{100*good/size:.2f}' if size else '—'


def line(values):
    return '| '+' | '.join(f'{v:,}' if isinstance(v, int) else v for v in values)+' |'


def lines(data):
    total, groups = data
    for d, c in total.items():
        yield line([d, c['no_trigger'], c['past_end'], c['held'], c['unavailable'], c['updated'],
                    c['right'], c['left'], c['both'], rate(c['both'], c['n']), rate(c['both'], c['updated'])])
    for d, c in total.items():
        yield line([d, c['initial'], c['gain'], c['loss'], c['lost_coverage'], c['both'],
                    c['control'], c['control_both']])
    for d, c in total.items():
        yield line([d, c['held'], c['held_both'], c['updated', 'one'], c['both', 'one'],
                    c['updated', 'multiple'], c['both', 'multiple'], c['both']+c['held_both']])
    for i, group in enumerate(groups, 1):
        a, b = group[0], group[8]
        yield line([i, a['n'], a['updated'], a['both'], b['updated'], b['both'],
                    f"{100*(b['both']-a['both'])/a['n']:+.2f}"])


def report(rows):
    data = summarize(rows)
    print(*lines(data), sep='\n')
    print('Pooled, equal, omit low/high, positive', *(round(float(a), 2) for a in sensitivity(data[1])))


if __name__ == '__main__':
    report(read(TABLE))
