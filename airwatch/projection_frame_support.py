"""Common exposure offsets on the fixed 30 Hz replay. No images or aircraft records needed."""
import csv
from pathlib import Path


RADII = (0, 1, 10, 20, 25)
ARMS = (('control', 0), ('along', -25), ('along', 25), ('right', -25), ('right', 25))
METRICS = Path(__file__).resolve().parents[1] / 'docs/metrics'
OUTCOMES = ('persistent', 'lost_support', 'new_control', 'quiet')


def ticks(radius_ms):
    """Include even boundary ticks and one odd sample per intersecting open interval."""
    if type(radius_ms) is not int or not 0 <= radius_ms <= 25:
        raise ValueError('radius outside the archived time grid')
    whole, remainder = divmod(240*radius_ms, 2000)
    edge = 2*whole + int(remainder != 0)
    return range(-edge, edge+1)


def require(ok):
    if not ok:
        raise ValueError('inconsistent frame selection counts')


def check(rows, parent):
    """Reconcile the published cells and time support with the original replay."""
    data = {}
    for row in rows:
        key = (row['axis'], int(row['shift_m']), int(row['radius_ms']))
        label = (row['membership'], row['fixed'])
        values = {k: int(row[k]) for k in ('nominal', 'all_fixed', *OUTCOMES)}
        cells = data.setdefault(key, {})
        require(label not in cells)
        cells[label] = values
        require(int(row['scheduled']) == 15840 and int(row['passages']) == 9)
        require(all(v >= 0 for v in values.values()))
        require(sum(values[k] for k in OUTCOMES) == values['nominal'])
        require(values['all_fixed'] <= values['persistent'])
        if row['membership'] == 'changed' or row['fixed'] in ('0', '1'):
            require(not values['all_fixed'])
        if row['membership'] == 'same':
            require(not values['lost_support'])
        if row['fixed'] == '4' or key[-1] == 0:
            require(values['nominal'] == values['all_fixed'])
        if key[0] == 'control':
            require(not values['new_control'])
        if row['fixed'] == '2+':
            lost = values['nominal']-values['persistent']
            affected = int(row['affected_passages'])
            require(int(lost > 0) <= affected <= min(lost, 9))
            require(abs(float(row['pooled_pct'])-100*lost/15840) < 1e-6)
            low, mean, high = (float(row[k]) for k in ('omit_low_pct', 'equal_pct', 'omit_high_pct'))
            require(0 <= low <= mean <= high <= 100)
            require((high > 0) == (lost > 0))
        else:
            require(all(row[k] == '' for k in ('affected_passages', 'pooled_pct', 'equal_pct',
                                                 'omit_low_pct', 'omit_high_pct')))
    require(set(data) == {(a, d, r) for a, d in ARMS for r in RADII})
    expected = {(m, str(n)) for m in ('same', 'changed') for n in range(5)}
    for arm in ARMS:
        source, = [v for v in parent if (v['profile'], v['clock'], v['axis'], int(v['shift_m']))
                   == ('guarded', 'shared', *arm)]
        require((int(source['scheduled']), int(source['passages'])) == (15840, 9))
        previous = None
        for radius in RADII:
            cells = data[(*arm, radius)]
            require(set(cells) == expected | {('same', '2+')})
            for k, v in cells['same', '2+'].items():
                require(v == sum(cells['same', str(j)][k] for j in (2, 3, 4)))
            def total(k, m=None):
                return sum(cells[label][k] for label in expected if m is None or label[0] == m)
            require(total('nominal') == int(source['at_zero']))
            current = (total('persistent'), total('all_fixed'), total('nominal', 'same'),
                       cells['same', '2+']['nominal'])
            if previous is not None:
                require(all(x <= y for x, y in zip(current, previous)))
            previous = current
            if radius == 25:
                for k in OUTCOMES:
                    require(total(k) == int(source['all_offsets' if k == 'persistent' else k]))
                require(total('nominal', 'changed') == int(source['changed_membership']))
                require(total('persistent', 'same') == int(source['stable_same_membership']))
    return data


def read(name):
    with (METRICS / (name+'.csv')).open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


if __name__ == '__main__':
    check(read('projection_frame_support'), read('projection_retiming'))
    print('Checked 250 cells and 25 overlapping subtotals.')
