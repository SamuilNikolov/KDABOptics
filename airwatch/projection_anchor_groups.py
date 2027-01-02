"""Reconcile paired warning counts for the two fixed selections of recordings."""
from collections import Counter
from itertools import product

from .projection_concentration import DATA, PARTS, read


TABLE = DATA/'projection_anchor_groups.csv'
GROUPS = tuple(product(('control', 'forward'), ('selected', 'other')))
STATES = tuple(product((0, 1), repeat=4))
BITS = ('control_measured', 'control_reference', 'forward_measured', 'forward_reference')


def summarize(hist):
    """Count marginal warnings and transitions on the common quiet controls."""
    def count(test):
        return sum(n for flags, n in hist.items() if test(*flags))

    return dict(
        usable=sum(hist.values()),
        measured_control=count(lambda m, r, a, b: m),
        reference_control=count(lambda m, r, a, b: r),
        control_both=count(lambda m, r, a, b: m and r),
        quiet_both=count(lambda m, r, a, b: not (m or r)),
        cleared=count(lambda m, r, a, b: m and not r),
        added=count(lambda m, r, a, b: r and not m),
        new_measured=count(lambda m, r, a, b: not m and a),
        new_reference=count(lambda m, r, a, b: not r and b),
        new_both=count(lambda m, r, a, b: not (m or r) and a and b),
        common_measured=count(lambda m, r, a, b: not (m or r) and a),
        common_reference=count(lambda m, r, a, b: not (m or r) and b),
        lost=count(lambda m, r, a, b: not (m or r) and a and not b),
        gained=count(lambda m, r, a, b: not (m or r) and b and not a),
        measured_extra=count(lambda m, r, a, b: not m and r and a),
        reference_extra=count(lambda m, r, a, b: m and not r and b))


def check_margins(hist, subset):
    prior = read(DATA/'projection_anchors.csv')
    s = summarize(hist)
    for axis, shift, j in [('control', '0', 0), ('along', '25', 2)]:
        row, = [v for v in prior if (v['profile'], v['clock'], v['axis'], v['shift_m'], v['subset'])
                == ('guarded', 'shared', axis, shift, subset)]
        counts = Counter()
        for state, n in hist.items():
            counts[state[j:j+2]] += n
        values = dict(usable=s['usable'], matched=s['usable'], both=counts[1, 1],
                      neither=counts[0, 0], measured_only=counts[1, 0], reference_only=counts[0, 1])
        values.update(measured=values['both']+values['measured_only'],
                      reference=values['both']+values['reference_only'])
        if axis == 'along':
            values.update(measured_new=s['new_measured'], reference_new=s['new_reference'],
                          new_both=s['new_both'], new_measured_only=s['lost']+s['measured_extra'],
                          new_reference_only=s['gained']+s['reference_extra'])
        if any(int(row[k]) != v for k, v in values.items()):
            raise ValueError('incompatible anchor margins')


def calculate(rows):
    cells = {key: {} for key in GROUPS}
    for row in rows:
        key = row['ranking'], row['part']
        bits = tuple(int(row[k]) for k in BITS)
        total, flagged = int(row['windows']), int(row['flagged'])
        if (key not in cells or bits not in STATES or bits in cells[key]
                or not 0 <= flagged <= total):
            raise ValueError('invalid joint cell')
        cells[key][bits] = total, flagged
    if any(set(hist) != set(STATES) for hist in cells.values()):
        raise ValueError('incomplete table')

    previous = [r for r in read(PARTS) if r['unit'] == 'recording']
    results = {}
    totals = {}
    for key, entries in cells.items():
        rank, part = key
        prior, = [r for r in previous if (r['endpoint'], r['part']) == key]
        all_cells = Counter({bits: x for bits, (x, _) in entries.items()})
        far = Counter({bits: f for bits, (_, f) in entries.items()})
        combined, flagged = totals.setdefault(rank, (Counter(), Counter()))
        combined.update(all_cells)
        flagged.update(far)
        s = summarize(all_cells)
        events, eligible = ((s['measured_control'], s['usable']) if rank == 'control'
                            else (s['new_measured'], s['usable']-s['measured_control']))
        if (events != int(prior['events']) or eligible != int(prior['opportunities'])
                or s['usable'] > 288*int(prior['groups'])):
            raise ValueError('incompatible recording subset')
        results[key] = dict(s, scheduled=288*int(prior['groups']), flagged=far.total(),
                            flagged_cleared=summarize(far)['cleared'])
    if totals['control'] != totals['forward']:
        raise ValueError('joint decisions changed between partitions')
    total, flagged = totals['control']
    for label, h in [('all', total), ('near', total-flagged), ('flagged', flagged)]:
        check_margins(h, label)
    return results


def published():
    return calculate(read(TABLE))


if __name__ == '__main__':
    for (rank, part), r in published().items():
        print(f"{rank:7} {part:8} controls {r['measured_control']} -> {r['reference_control']} "
              f"({r['cleared']} cleared, {r['added']} added) of {r['usable']}. "
              f"New forward {r['new_measured']} -> {r['new_reference']}. "
              f"On {r['quiet_both']} quiet at both points, {r['common_measured']} -> "
              f"{r['common_reference']} ({r['lost']} lost, {r['gained']} gained).")
