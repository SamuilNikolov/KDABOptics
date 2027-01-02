"""Concentration of simulated warnings on fixed recordings and passages."""
import csv
from collections import Counter, defaultdict
from pathlib import Path


DATA = Path(__file__).resolve().parents[1]/'docs/metrics'
HIST = DATA/'projection_concentration_histogram.csv'
PARTS = DATA/'projection_concentration_counts.csv'
GROUPS = {'passage': 9, 'recording': 55, 'block': 165}
ENDPOINTS = ('control', 'forward', 'right', 'excess')
RUNS = 64


def read(path):
    with path.open(encoding='utf8', newline='') as stream:
        return list(csv.DictReader(stream))


def ranks(freq):
    """Minimum set reaching half, then include every group tied at the cutoff."""
    if not freq or any(type(x) is not int or x < 0 or type(n) is not int or n < 1
                       for x, n in freq.items()):
        raise ValueError('invalid contribution frequencies')
    total = sum(x*n for x, n in freq.items())
    if not total:
        raise ValueError('empty endpoint')
    need = (total+1)//2
    count = events = 0
    for x in sorted(freq, reverse=True):
        if events + x*freq[x] >= need:
            return dict(groups=sum(freq.values()), contributors=sum(freq.values())-freq.get(0, 0),
                        total=total, peak=max(freq), cutoff=x,
                        minimum=count+(need-events+x-1)//x,
                        included=count+freq[x], selected=events+x*freq[x])
        events += x*freq[x]
        count += freq[x]
    raise ValueError('missing cutoff')


def partition(groups):
    """Rows per group are (event count, opportunity count), original followed by repeats."""
    rows = list(groups)
    if not rows or len(rows[0]) < 2:
        raise ValueError('missing repeats')
    for row in rows:
        if len(row) != len(rows[0]) or any(not 0 <= events <= possible for events, possible in row):
            raise ValueError('incompatible counts')
    freq = Counter(row[0][0] for row in rows)
    cut = ranks(freq)['cutoff']
    parts = []
    for keep in (True, False):
        group = [row for row in rows if (row[0][0] >= cut) == keep]
        parts.append(dict(part='selected' if keep else 'other', groups=len(group),
                          events=sum(row[0][0] for row in group),
                          opportunities=sum(row[0][1] for row in group),
                          repeat_events=sum(x for row in group for x, _ in row[1:]),
                          repeat_opportunities=sum(n for row in group for _, n in row[1:])))
    return freq, parts


def totals():
    """Recover the totals of the original and the 64 later panels from their means."""
    rows = read(DATA/'projection_repeats.csv')
    result = {}
    for key, axis in zip((*ENDPOINTS, 'usable'),
                         ('control', 'along', 'right', 'right_minus_along', 'control')):
        metric = 'window_support' if key == 'usable' else 'window_event'
        r, = [v for v in rows if (v['endpoint'], v['clock'], v['axis'], v['scale'])
              == (metric, 'shared', axis, 'count')]
        value = float(r['average'])*RUNS
        if int(r['repeats']) != RUNS or abs(value-round(value)) > 1e-5:
            raise ValueError('unrecognized panel')
        result[key] = int(float(r['original'])), round(value)
    for i in (0, 1):
        if (result['right'][i]+result['control'][i] != result['usable'][i]
                or result['right'][i]-result['forward'][i] != result['excess'][i]):
            raise ValueError('incompatible paired totals')
    return result


def calculate(hist, parts):
    expected = {(u, e) for u in GROUPS for e in ENDPOINTS}
    freq = defaultdict(dict)
    counts = defaultdict(dict)
    for r in hist:
        key = r['unit'], r['endpoint']
        x = int(r['events'])
        if x in freq[key]:
            raise ValueError('duplicate frequency')
        freq[key][x] = int(r['groups'])
    for r in parts:
        key = r['unit'], r['endpoint']
        if r['part'] in counts[key]:
            raise ValueError('duplicate subset')
        counts[key][r['part']] = {k: int(r[k]) for k in (
            'groups', 'events', 'opportunities', 'repeat_events', 'repeat_opportunities')}
    if set(freq) != expected or set(counts) != expected:
        raise ValueError('incomplete comparisons')
    total = totals()
    output = {}
    for key, distribution in freq.items():
        unit, endpoint = key
        rank = ranks(distribution)
        pair = counts[key]
        if set(pair) != {'selected', 'other'} or rank['groups'] != GROUPS[unit]:
            raise ValueError('incorrect grouping')
        a, b = pair['selected'], pair['other']
        if (a['groups'] != rank['included'] or a['events'] != rank['selected']
                or b['groups'] != rank['groups']-rank['included']
                or b['events'] != rank['total']-rank['selected']):
            raise ValueError('incompatible rank totals')
        result = dict(rank)
        opportunities = total['usable' if endpoint == 'control' else 'right']
        cap = dict(passage=15840, recording=288, block=96)[unit]
        if rank['peak'] > cap:
            raise ValueError('impossible event count')
        for i, prefix in enumerate(('', 'repeat_')):
            x, n = prefix+'events', prefix+'opportunities'
            for s in (a, b):
                if not 0 <= s[x] <= s[n] <= cap*s['groups']*(RUNS if i else 1):
                    raise ValueError('invalid subset count')
                if endpoint == 'right' and s[x] != s[n]:
                    raise ValueError('rightward outcome inconsistent with support')
            if a[x]+b[x] != total[endpoint][i] or a[n]+b[n] != opportunities[i]:
                raise ValueError('incompatible panel totals')
            result[prefix+'event_pct'] = 100*a[x]/total[endpoint][i]
            result[prefix+'opportunity_pct'] = 100*a[n]/opportunities[i]
        output[key] = result
    return output


def published():
    return calculate(read(HIST), read(PARTS))


if __name__ == '__main__':
    for (unit, endpoint), r in published().items():
        print(f"{unit:10} {endpoint:8} {r['contributors']:3}/{r['groups']:3} nonzero, "
              f"max {r['peak']:5}, {r['minimum']:3} for half, {r['included']:3} with ties, "
              f"{r['selected']:5}/{r['total']:5} events. Shares of events / opportunities "
              f"{r['event_pct']:.2f} / {r['opportunity_pct']:.2f} %, "
              f"later {r['repeat_event_pct']:.2f} / {r['repeat_opportunity_pct']:.2f} %")
