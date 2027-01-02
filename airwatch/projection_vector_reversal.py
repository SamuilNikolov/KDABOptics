"""Paired lateral sign recovery at the first warning and at fixed later cutoffs."""
from collections import Counter
from fractions import Fraction

from . import projection_vector_axes as axes
from . import projection_vector_first as first
from . import projection_vector_schedule as schedule
from .projection_vector_first import frequency, read
from .projection_vector_sign import published


TABLE = 'projection_vector_reversal'
KEYS = ('row', 'coverage', 'control_warn', 'first', 'normal', 'course')
TIMES = ('6', '10', '14')
STATES = 'BRLU'


def require(ok):
    if not ok:
        raise ValueError('inconsistent paired lateral fits')


def correct(code, side):
    return code in ('B', side)


def point(code, side):
    if code in ('U', '-'):
        return code
    return 'P' if correct(code, side) else 'N'


def contribution(path):
    """The first character always denotes the first warning, even for partial coverage."""
    c = Counter(n=1)
    for i, status in enumerate(path):
        c[i, status] += 1
        if i:
            if 'U' in (path[0], status):
                c[i, 'missing'] += 1
            elif (path[0] == 'B') != (status == 'B'):
                c[i, 'gain' if status == 'B' else 'loss'] += 1
    return c


def weighted(c, counts, n):
    for k, v in counts.items():
        c[k] += v*n


def summarize(rows):
    # Reconcile both first-warning projections within each anonymous passage.
    original = read(axes.TABLE)
    _, groups = axes.summarize(original)
    expected, actual = Counter(), Counter()
    for r in original:
        arm = r['stream']
        if arm != 'control':
            require(r['course'] != 'Z' and r['normal'] != 'Z')
            expected[r['row'], arm, r['first'], r['normal'], r['course']] += frequency(r['encounters'])
    wide, quiet, warned = Counter(), Counter(), Counter()
    complete = [Counter() for _ in groups]
    quiet_right, control_counts, quiet_by, seen = Counter(), Counter(), Counter(), set()
    expected_support, actual_support = Counter(), Counter()
    for r in read(schedule.TABLE):
        used = r['right'].count('W')
        cov = 'full' if used == 3 else 'partial' if used else 'empty'
        time = TIMES[r['right'].index('W')] if used else 'unusable'
        sign = dict(C='P', I='N', U='U').get(r['right_fit'][0], '-')
        expected_support[cov, int('W' in r['control']), time, sign] += frequency(r['encounters'])
    for r in rows:
        require(set(r) == {*KEYS, 'encounters'})
        key = tuple(str(r[k]) for k in KEYS)
        label, coverage, control, t, normal, path = key
        i = frequency(label)-1
        n = frequency(r['encounters'])
        require(n > 0 and key not in seen and 0 <= i < len(complete))
        seen.add(key)
        require(control in ('0', '1'))
        control_counts[i] += n*int(control)
        if coverage == 'empty':
            require((control, t, normal, path) == ('0', 'unusable', '-', '-'))
        else:
            require(coverage in ('full', 'partial') and t in TIMES)
            require(len(normal) == 1 and normal in STATES and set(path) <= set(STATES))
            require(len(path) == (3 if coverage == 'full' else 1))
            require((path[0] == 'U') == (normal == 'U'))
            weighted(wide, contribution(path[0]), n)
            wide['normal', normal] += n
            if coverage == 'full':
                require(t == '6' and path[-1] != 'U' and 'U' not in path.lstrip('U'))
                weighted(complete[i], contribution(path), n)
                weighted(warned if int(control) else quiet, contribution(path), n)
                if not int(control):
                    quiet_by[i] += n
                    quiet_right[''.join('U' if s == 'U' else 'C' if correct(s, 'R') else 'I'
                                        for s in path)] += n
        actual_support[coverage, int(control), t, point(path[0], 'R')] += n
        for arm, side in (('right', 'R'), ('left', 'L')):
            actual[label, arm, t, point(normal, side), point(path[0], side)] += n
    require(actual == expected and actual_support == expected_support)
    group_rows = read('projection_vector_ellipse_groups')
    for i, row in enumerate(group_rows):
        require((quiet_by[i], control_counts[i]) == (int(row['quiet_complete']), int(row['control_warn'])))
    common = quiet + warned
    require(common == sum(complete, Counter()))
    prior = published()
    for side, shift in (('R', 25), ('L', -25)):
        p = prior['right', shift]
        for c, size, both, signed in ((common, 'complete', 'both', 'correct'),
                                      (quiet, 'quiet', 'both_quiet', 'correct_quiet')):
            require((c['n'], c[2, 'B'], c[2, 'B']+c[2, side]) == (p[size], p[both], p[signed]))
    old = Counter()
    for r in read(first.TABLE):
        old[r['right_signs']] += frequency(r['encounters'])
    require(quiet_right == old)
    (control, _, right), *_ = schedule.summarize(read(schedule.TABLE), read(schedule.GROUPS))
    require(common[0, 'B']+common[0, 'R'] == right['complete_correct'])
    require(wide['n'] == right['any_warning'] and sum(control_counts.values()) == control['any_warning'])
    for c in (*complete, common, quiet, warned):
        for j in (1, 2):
            require(sum(c[j, side] for side in STATES) == c['n'])
            if not c[j, 'missing']:
                require(c[j, 'B']-c[0, 'B'] == c[j, 'gain']-c[j, 'loss'])
    return wide, common, quiet, warned, complete


def sensitivity(groups):
    counts = [c[2, 'B']-c[0, 'B'] for c in groups]
    total, size = sum(counts), sum(c['n'] for c in groups)
    require(len(groups) == 9 and all(0 < c['n'] < size for c in groups))
    individual = [Fraction(100*a, c['n']) for a, c in zip(counts, groups, strict=True)]
    left = [Fraction(100*(total-a), size-c['n']) for a, c in zip(counts, groups, strict=True)]
    return (Fraction(100*total, size), min(left), max(left), sum(individual)/len(groups),
            sum(a > 0 for a in counts))


def lines(data):
    wide, common, quiet, warned, groups = data
    for name, c in [('All', wide), ('Complete', common), ('Quiet', quiet), ('Warned', warned)]:
        for i in (('normal', 0) if name == 'All' else range(3)):
            time = ('Bearing' if i == 'normal' else 'Course') if name == 'All' else TIMES[i]
            values = [c['n'], *(c[i, s] for s in STATES)]
            delta = [c[i, 'gain'], c[i, 'loss']] if i in (1, 2) else []
            yield '| '+' | '.join([name, time, *(f'{x:,}' for x in values+delta),
                                     *(['—', '—'] if not delta else [])])+' |'
    for i, c in enumerate(groups, 1):
        values = [i, c['n'], *(c[j, 'B'] for j in range(3)), c[2, 'gain'], c[2, 'loss']]
        yield '| '+' | '.join([*(f'{x:,}' for x in values),
                              f"{100*(c[2, 'B']-c[0, 'B'])/c['n']:+.2f}"])+' |'


def report(rows):
    data = summarize(rows)
    print(*lines(data), sep='\n')
    print('Pooled change, omit min, max, equal, improving',
          *(round(float(a), 2) for a in sensitivity(data[-1])))


if __name__ == '__main__':
    report(read(TABLE))
