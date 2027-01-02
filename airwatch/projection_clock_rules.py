"""Reconcile joint warning counts on the same simulated windows under three timing rules."""
from collections import Counter
from .projection_frame_support import read


RULES = ('shared', 'nominal', 'receipt')
SCENARIOS = (('control', 0), ('along', 25), ('right', 25))
N = 15840


def require(test):
    if not test:
        raise ValueError('inconsistent joint clock counts')


def calculate(rows, grouped, parent):
    counts = Counter()
    for r in rows:
        key = tuple(int(r[k]) for k in ('usable', 'same', 'control', 'forward', 'right'))
        u, same, *events = key
        require(0 <= u <= 7 and same in (0, 1) and (not same or u == 7))
        require(all(0 <= m <= 7 and m & u == m for m in events))
        require(key not in counts and int(r['windows']) > 0)
        counts[key] = int(r['windows'])
    require(sum(counts.values()) == N)
    def tally(predicate):
        return sum(n for k, n in counts.items() if predicate(*k))
    base = tally(lambda u, s, c, f, r: s)
    quiet = tally(lambda u, s, c, f, r: s and not c)
    complete = tally(lambda u, s, c, f, r: u == 7)
    result = {}
    quiet_sizes = None
    require({r['clock'] for r in grouped} == set(RULES))
    for j, clock in enumerate(RULES):
        bit = 1 << j
        def total(index, predicate):
            return sum(n for key, n in counts.items() if predicate(key[index], key[2]))
        usable = tally(lambda u, s, c, f, r: u & bit)
        for i, (axis, shift) in enumerate(SCENARIOS, 2):
            ref, = [v for v in parent if (v['profile'], v['clock'], v['axis'], int(v['shift_m']))
                    == ('guarded', clock, axis, shift)]
            require(int(ref['windows']) == N and int(ref['usable']) == int(ref['matched']) == usable)
            require(total(i, lambda w, c: w & bit) == int(ref['warnings']) == int(ref['matched_warnings']))
            require(total(i, lambda w, c: c & bit) == int(ref['matched_control']))
            require(total(i, lambda w, c: w & bit and not c & bit) == int(ref['gained_alerts']))
            require(total(i, lambda w, c: c & bit and not w & bit) == int(ref['lost_alerts']))
        control = tally(lambda u, s, c, f, r: s and c & bit)
        forward = tally(lambda u, s, c, f, r: s and not c and f & bit)
        right = tally(lambda u, s, c, f, r: s and not c and r & bit)
        both = tally(lambda u, s, c, f, r: s and not c and f & 1 and f & bit)
        reference = tally(lambda u, s, c, f, r: s and not c and f & 1)
        lost, gained = reference-both, forward-both
        hist = Counter()
        for row in grouped:
            if row['clock'] != clock:
                continue
            key = tuple(int(row[k]) for k in ('quiet', 'forward', 'right'))
            q, f, r = key
            require(0 <= f <= q and 0 <= r <= q and key not in hist)
            hist[key] = int(row['multiplicity'])
            require(hist[key] > 0)
        require(sum(hist.values()) == 9)
        sizes = sorted(q for (q, f, r), m in hist.items() for _ in range(m))
        if quiet_sizes is None:
            quiet_sizes = sizes
        require(sizes == quiet_sizes)
        require([sum(k[i]*n for k, n in hist.items()) for i in range(3)] == [quiet, forward, right])
        more = sum(n for (q, f, r), n in hist.items() if r > f)
        result[clock] = dict(usable=usable, complete=complete, matched=base, controls=control,
                             quiet=quiet, forward=forward, right=right, more=more, both=both,
                             neither=quiet-both-lost-gained, lost=lost, gained=gained)
    return result


def published():
    return calculate(read('projection_clock_rules'), read('projection_clock_direction'), read('report_projection'))


if __name__ == '__main__':
    for name, result in published().items():
        print(name, result)
