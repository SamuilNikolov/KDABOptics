"""Distinguish direction-specific support from a common three-way comparison."""
from collections import Counter, defaultdict
from math import fsum

from .rooftop_manifest import require
from .rooftop_score import squared


ARMS = ('forward', 'right')
CELLS = ('neither', 'forward_alone', 'right_alone', 'both')


def window(pairs, focal):
    """All three sets originate from one loop over frozen frame and update choices."""
    def warns(arm):
        samples = list(pairs[arm].values())
        return squared(samples, focal) >= 25 if len(samples) >= 2 else None

    original = warns('control')
    decisions = {arm: warns(arm) for arm in ARMS}
    out = Counter(right_pairs=len(pairs['right']), right_usable=decisions['right'] is not None,
                  right_warnings=decisions['right'] is True)
    matched = {}
    for arm in ARMS:
        matched[arm] = original is not None and pairs['control'].keys() == pairs[arm].keys()
        if matched[arm]:
            out[arm+'_matched'] = 1
            out[arm+'_quiet'] = int(not original)
            out[arm+'_gain'] = int(not original and decisions[arm])
            out[arm+'_loss'] = int(original and not decisions[arm])
    if all(matched.values()):
        out['common_matched'] = 1
        if original:
            out['common_warned'] = 1
        else:
            cell = CELLS[int(decisions['forward'])+2*int(decisions['right'])]
            out[cell] = 1
            out['common_quiet'] = 1
    return out


def percent(n, d):
    return 100*n/d if d else None


def summarize(rows, original, eligible, projection):
    total = Counter()
    groups = {name: defaultdict(list) for name in ('flight', 'session')}
    for flight, session, counts in rows:
        total.update(counts)
        groups['flight'][flight].append(counts)
        groups['session'][session].append(counts)
    n = 3*len(rows)
    require(total['right_pairs']+total['right_outside']+projection['missing_position']
            + projection['missing_course'] == eligible)
    for k in ('matched', 'gain', 'loss'):
        require(total['forward_'+k] == original[k])
    require(total['forward_quiet'] == original['both_quiet']+original['gain'])
    require(total['common_quiet'] == sum(total[k] for k in CELLS))
    require(total['common_quiet']+total['common_warned'] == total['common_matched'])
    own = {}
    for arm in ARMS:
        counts = {k: total[arm+'_'+k] for k in ('matched', 'quiet', 'gain', 'loss')}
        common_gains = total[arm+'_alone']+total['both']
        require(total['common_matched'] <= counts['matched'] <= n)
        require(0 <= counts['gain']-common_gains <= counts['quiet']-total['common_quiet'])
        counts['gain_outside_common'] = counts['gain']-common_gains
        counts['gain_pct_quiet'] = percent(counts['gain'], counts['quiet'])
        own[arm] = counts
    difference = total['right_alone']-total['forward_alone']
    rates = dict(pooled=percent(difference, n))
    for name, group in groups.items():
        rates['equal_'+name] = (fsum(percent(sum(c['right_alone']-c['forward_alone'] for c in batch),
                                            3*len(batch)) for batch in group.values())/len(group)
                                if group else None)
    return dict(scheduled=n, right_pairs=total['right_pairs'], right_outside=total['right_outside'],
                right_usable=total['right_usable'], right_warnings=total['right_warnings'],
                by_direction=own, common_matched=total['common_matched'], common_warned=total['common_warned'],
                common_quiet=total['common_quiet'], gains_on_common_quiet={k: total[k] for k in CELLS},
                right_minus_forward_pp_scheduled=rates,
                right_minus_forward_pp_common_quiet=percent(difference, total['common_quiet']))
