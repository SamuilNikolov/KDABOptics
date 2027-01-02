"""Exact phase cells for a common ±1 ms request perturbation on the 30 Hz replay."""
from dataclasses import dataclass
from fractions import Fraction
from statistics import mean

from .projection_frame_support import ARMS, OUTCOMES, check, read, require


# 60,000 units/s. The archived replay has 240 ticks/s and even-tick boundaries.
HALF_FRAME = 1000
BOUNDARY = 500
RADIUS = 60


@dataclass(frozen=True)
class Cell:
    start: int
    end: int
    nominal_tick: int
    test_ticks: tuple[int, ...]

    @property
    def width(self):
        return self.end - self.start


def representative(t):
    """Use the exact boundary, otherwise the archived midpoint of its open region."""
    q, remainder = divmod(t, BOUNDARY)
    return 2*q + int(remainder != 0)


def cells():
    edges = range(-HALF_FRAME, HALF_FRAME+1, BOUNDARY)
    cuts = sorted({t+d for t in edges for d in (-RADIUS, 0, RADIUS)
                   if abs(t+d) <= HALF_FRAME})
    # Preserve singleton boundaries for extrema. Only open cells contribute to a mean.
    for a, b in zip(cuts, [*cuts[1:], None], strict=True):
        for end in ((a, b) if b is not None else (a,)):
            x = (a+end)//2
            lo, hi = representative(x-RADIUS), representative(x+RADIUS)
            yield Cell(a, end, representative(x), tuple(range(lo, hi+1)))


SPAN = 2*HALF_FRAME
SCHEDULED = 15840
FIELDS = ('nominal', *OUTCOMES)


def summary(rows, hist, parent, support):
    """Reconstruct the pooled and equally weighted phase results from aggregate counts."""
    earlier = check(support, parent)
    parts = tuple(cells())
    require(len(rows) == len(parts)*len(ARMS))
    require({(r['axis'], int(r['shift_m'])) for r in hist} == set(ARMS))
    results = {}
    for arm in ARMS:
        def matches(row):
            return (row['axis'], int(row['shift_m'])) == arm
        ref, = [r for r in parent if matches(r) and (r['clock'], r['profile']) == ('shared', 'guarded')]
        samples = [v for v in rows if matches(v)]
        require(len(samples) == len(parts))
        integral = dict.fromkeys((*FIELDS, 'lost'), 0)
        ranges = {name: [] for name in integral}
        persistent = {}
        for p, r in zip(parts, samples, strict=True):
            require(tuple(int(r[f]) for f in ('start', 'end', 'nominal_tick', 'first_tick', 'last_tick'))
                    == (p.start, p.end, p.nominal_tick, p.test_ticks[0], p.test_ticks[-1]))
            require(int(r['scheduled']) == SCHEDULED)
            v = {field: int(r[field]) for field in integral}
            require(all(0 <= n <= SCHEDULED for n in v.values()))
            require(v['nominal'] == int(ref[f'events_{p.nominal_tick:+d}']))
            require(sum(v[k] for k in OUTCOMES) == v['nominal'])
            require(v['lost'] == v['nominal'] - v['persistent'])
            require(v['persistent'] <= min(int(ref[f'events_{j:+d}']) for j in p.test_ticks))
            require(v['persistent'] >= int(ref['all_offsets']))
            require(persistent.setdefault(p.test_ticks, v['persistent']) == v['persistent'])
            if len(p.test_ticks) == 1:
                require(v['lost'] == 0)
            if arm[0] == 'control':
                require(v['new_control'] == 0)
            if p.start == p.end == 0:
                original = v.copy()
                old = earlier[*arm, 1]
                for k in FIELDS:
                    require(sum(c[k] for (_, n), c in old.items() if n != '2+') == v[k])
            for name in integral:
                integral[name] += v[name]*p.width
                ranges[name].append(v[name])
        for outer in persistent:
            for inner in persistent:
                if set(inner) <= set(outer):
                    require(persistent[inner] >= persistent[outer])

        # A histogram of integral loss counts keeps all passage labels private.
        rates = []
        pooled = windows = 0
        seen = set()
        for r in filter(matches, hist):
            n, m, k = (int(r[f]) for f in ('scheduled', 'loss_integral', 'multiplicity'))
            require(n > 0 and n % 288 == 0 and 0 <= m <= 8*RADIUS*n and m % RADIUS == 0)
            require(1 <= k <= 9 and (n, m) not in seen)
            seen.add((n, m))
            rates.extend([Fraction(100*m, SPAN*n)]*k)
            pooled += m*k
            windows += n*k
        require(len(rates) == 9 and windows == SCHEDULED and pooled == integral['lost'])
        omitted = [mean(rates[:i]+rates[i+1:]) for i in range(len(rates))]
        averages = {k: Fraction(v, SPAN) for k, v in integral.items()}
        results[arm] = dict(original=original, averages=averages,
                            ranges={k: (min(x), max(x)) for k, x in ranges.items()},
                            pooled_pct=100*averages['lost']/SCHEDULED, equal_pct=mean(rates),
                            omit_low_pct=min(omitted), omit_high_pct=max(omitted))
    return results


def published():
    return summary(read('projection_frame_phase'), read('projection_frame_phase_groups'),
                   read('projection_retiming'), read('projection_frame_support'))


if __name__ == '__main__':
    for key, result in published().items():
        counts = ' '.join(f'{name}={float(n):.3f}' for name, n in result['averages'].items())
        rates = ' '.join(f'{name}={float(v):.6f}' for name, v in result.items() if name.endswith('_pct'))
        print(key, counts, rates, result['ranges'], result['original'])
