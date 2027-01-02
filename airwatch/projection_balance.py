"""Separate changes in total warnings from paired changes on identical reports."""
import csv
from itertools import product
from pathlib import Path


DATA = Path(__file__).resolve().parents[1]/'docs/metrics'
SIZES = (5, 10, 15, 20, 25, 40, 60, 100)
CASES = {('control', 0)} | {(axis, sign*m) for axis, sign, m in
                            product(('along', 'right'), (-1, 1), SIZES)}
KEYS = {(profile, clock, axis, m) for profile, clock in
        product(('guarded', 'bundled'), ('shared', 'receipt', 'nominal', 'late100'))
        for axis, m in CASES}


def balance(*, original, displaced, gain, loss, both, matched, original_only, displaced_only,
            changed, original_only_warned, displaced_only_warned):
    """The two 'only' counts refer to availability, independently of the warning."""
    values = (original, displaced, gain, loss, both, matched, original_only, displaced_only,
              changed, original_only_warned, displaced_only_warned)
    if any(type(n) is not int or n < 0 for n in values):
        raise ValueError('invalid warning counts')
    if (gain+loss+both > matched or original_only_warned > original_only
            or displaced_only_warned > displaced_only):
        raise ValueError('events exceed support')
    u0 = original-both-loss
    ud = displaced-both-gain
    changed_before, changed_after = u0-original_only_warned, ud-displaced_only_warned
    if not (0 <= changed_before <= changed and 0 <= changed_after <= changed):
        raise ValueError('invalid warnings on changed reports')
    return dict(raw_change=displaced-original, matched_change=gain-loss,
                unmatched_change=ud-u0, unmatched_original=u0, unmatched_displaced=ud,
                changed_original=changed_before, changed_displaced=changed_after)


def index(rows):
    by_key = {}
    for r in rows:
        key = r['profile'], r['clock'], r['axis'], int(r['shift_m'])
        if key in by_key:
            raise ValueError('duplicate condition')
        by_key[key] = r
    if set(by_key) != KEYS:
        raise ValueError('incomplete panel')
    return by_key


def calculate(support, threshold):
    raw = index(support)
    fixed = index(r for r in threshold if r['rule'] == 'fixed')
    output = {}
    for key, row in raw.items():
        control = raw[key[:2]+('control', 0)]
        compared = fixed[key]
        for x, y in (('scheduled', 'scheduled'), ('window_usable', 'available'),
                     ('warnings', 'warnings'), ('same_mask', 'paired'), ('new_warnings', 'gained')):
            if int(row[x]) != int(compared[y]):
                raise ValueError('support and threshold tables disagree')
        counts = dict(original=int(control['warnings']), displaced=int(row['warnings']),
                      gain=int(row['new_warnings']), loss=int(compared['cleared']),
                      both=int(row['continued']), matched=int(row['same_mask']),
                      original_only=int(row['lost']), displaced_only=int(row['recovered']),
                      changed=int(row['changed_mask']), original_only_warned=int(row['lost_control_warnings']),
                      displaced_only_warned=int(row['recovered_warnings']))
        result = balance(**counts)
        common = counts['matched']+counts['changed']
        if (int(row['scheduled']) != 15840
                or int(control['window_usable']) != common+counts['original_only']
                or int(row['window_usable']) != common+counts['displaced_only']
                or common+counts['original_only']+counts['displaced_only'] > 15840
                or counts['gain']+counts['both'] != int(row['same_warnings'])
                or result['changed_displaced'] != int(row['changed_warnings'])):
            raise ValueError('inconsistent membership totals')
        if key[2] == 'control' and any(counts[k] for k in (
                'gain', 'loss', 'original_only', 'displaced_only', 'changed')):
            raise ValueError('control differs from itself')
        output[key] = dict(counts, **result)
    return output


def published():
    with ((DATA/'projection_support.csv').open(encoding='utf8', newline='') as support,
          (DATA/'projection_thresholds.csv').open(encoding='utf8', newline='') as threshold):
        return calculate(csv.DictReader(support), csv.DictReader(threshold))


if __name__ == '__main__':
    data = published()
    shifts = [v for k, v in data.items() if k[2] != 'control']
    changed = [v for v in shifts if v['unmatched_change']]
    print(f'{len(changed)} of {len(shifts)} displacements differ between raw and matched counts')
    print('Guarded with estimated age. Columns are raw change, matched change and remainder.')
    for (profile, clock, axis, shift), v in data.items():
        if (profile, clock) == ('guarded', 'shared') and (v['unmatched_change'] or shift == 25):
            print(f"{axis:6} {shift:4} m  {v['raw_change']:6} {v['matched_change']:6} "
                  f"{v['unmatched_change']:6}")
