"""Shared optical observations in a lateral window estimate and a two-component fit."""
from collections import Counter

from . import projection_vector_overlap as first
from .projection_vector_overlap import TIMES, frequency, read


TABLE = 'projection_shared_frames'
USES = TABLE+'_uses'
WINDOWS = ('first', 'second', 'third')
COLUMNS = ('large', 'prefix', 'decision', 'matched')


def require(ok):
    if not ok:
        raise ValueError('incompatible counts of shared frames')


def counts(rows, keys):
    seen = set()
    for row in rows:
        require(set(row) == {*keys, 'count'})
        k = tuple(row[name] for name in keys)
        n = frequency(row['count'])
        require(k not in seen and n > 0)
        seen.add(k)
        yield k, n


def summarize(rows, uses):
    # The tables are grouped by recording and history, or by recording and exposure.
    # No key identifying an individual recording, history or exposure is published.
    cells = first.summarize(read(first.TABLE), read(first.GROUPS))
    earlier = first.reuse(read(first.USES), cells)
    pooled = sum(cells.values(), Counter())
    large, = (r for r in read('projection_display_overlap')
              if (r['profile'], r['clock'], r['shift_m']) == ('guarded', 'shared', '-25'))
    c = Counter()
    for fields, n in counts(rows, ('cutoff', *WINDOWS)):
        cutoff, *pattern = fields
        require(cutoff in (*TIMES, '-') and set(pattern) <= {'0', '1'})
        m = pattern.count('1')
        c['scheduled'] += n
        c['large'] += n*m
        c['large_histories'] += n*bool(m)
        c['multiplicity', m] += n
        for t, bit in zip(TIMES, pattern, strict=True):
            c['large_at', t] += n*(bit == '1')
        if cutoff != '-':
            i = TIMES.index(cutoff)
            require('1' not in pattern[:i])
            c['triple'] += n
            c['cutoff', cutoff] += n
            c['common_replay'] += n*bool(m)
            c['common_window'] += n*(pattern[i] == '1')
            c['later'] += n*pattern[i+1:].count('1')
    require(c['scheduled'] == pooled['scheduled'] and 3*c['scheduled'] == int(large['scheduled']))
    require(c['large'] == int(large['large']) == int(large['large_warned']))
    require(c['large_histories'] == int(large['large_histories']))
    require(sum(c['large_at', t] > 0 for t in TIMES) == int(large['large_blocks']))
    require(c['triple'] == pooled[1, 1, 1] == pooled['same'])
    for t in TIMES:
        require(c['cutoff', t] == pooled['triple_time', t, t, t])
    require(int(large['large_recordings']) == pooled['recordings'] == 1)
    # Each set exhausts the 96 report histories of a single recording.
    require(c['large_histories'] == c['triple'] == 96)
    require(c['common_replay'] in (0, 96))
    aligned = Counter()
    for fields, n in counts(uses, COLUMNS):
        a, b, d, k = map(frequency, fields)
        require(0 <= d <= b <= c['triple'] and 0 <= a <= c['large_histories'] and a+b > 0)
        total = c['large_histories'] + c['triple'] - c['common_replay']
        require(max(0, a+b-total) <= k <= min(a, d, c['common_window']))
        require(d-k <= c['triple']-c['common_window'])
        if b:
            aligned[b, d] += n
        c.update(large_uses=n*a, prefix=n*b, decision=n*d, matched=n*k, union=n,
                 shared=n*bool(a and b), only_large=n*bool(a and not b),
                 only_prefix=n*bool(b and not a), large_shared_uses=n*a*bool(b),
                 shared_in_history=n*bool(k))
    expected = Counter({(int(r['prefix_uses']), int(r['block_uses'])): int(r['exposures'])
                        for r in read(first.USES)})
    require(aligned == expected)
    require(c['large_uses'] == int(large['large_exposure_uses']))
    require(c['shared']+c['only_large'] == int(large['large_distinct_exposures']))
    require(c['shared']+c['only_prefix'] == earlier['exposures'])
    require(c['prefix'] == earlier['prefix'] and c['decision'] == earlier['block'])
    require(2*c['common_window'] <= c['matched'] <= 4*c['common_window'])
    require(2*(c['triple']-c['common_window']) <= c['decision']-c['matched'] <= 4*(c['triple']-c['common_window']))
    require(2*(c['large']-c['common_window']) <= c['large_uses']-c['matched'] <= 4*(c['large']-c['common_window']))
    require(not c['shared'] or c['common_replay'] == 96)
    return c


if __name__ == '__main__':
    print(dict(summarize(read(TABLE), read(USES))))
