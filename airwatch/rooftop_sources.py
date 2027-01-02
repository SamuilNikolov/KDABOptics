"""Check the events behind a version 2 rooftop manifest without printing private records."""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path

from .rooftop_coverage import coverage
from .rooftop_manifest import (PrivateParser, audit, fields, integer, label, reject_constant,
                              require, unique_pairs)


ROLES = ('exposure', 'first_receipt', 'position_epoch', 'age_at_first_receipt')
OTHER_EVENTS = ('source_measurement', 'transmission', 'publication', 'processing', 'unknown')
TIMING = {'independent_epoch': 'position_epoch', 'independent_age': 'age_at_first_receipt'}


def index_sources(register):
    fields(register, 'version sources')
    require(integer(register['version']) == 1 and type(register['sources']) is list)
    index = {}
    for item in register['sources']:
        fields(item, 'record event clock_groups uncertainty independent_of_target_fit')
        key = label(item['record'])
        require(key not in index and item['event'] in ROLES + OTHER_EVENTS)
        require(item['uncertainty'] in ('outer_bound', 'standard_deviation', 'unknown'))
        independent = item['independent_of_target_fit']
        require(independent is None or type(independent) is bool)
        groups = item['clock_groups']
        if groups is not None:
            require(type(groups) is list and groups and len(set(map(label, groups))) == len(groups))
        index[key] = item
    return index


def reason(source, expected):
    """Report only a fixed reason code, never the record or clock name."""
    if source is None:
        return 'unregistered'
    if source['event'] != expected:
        return 'different_event'
    if source['independent_of_target_fit'] is not True:
        return 'target_dependence_unresolved'
    if source['uncertainty'] != 'outer_bound':
        return 'no_outer_bound'
    if source['clock_groups'] is None:
        return 'undocumented_clocks'
    return None


def screen_sources(manifest, register):
    """Return a private copy with unsupported timing evidence withheld, plus public counts."""
    require(integer(manifest['version']) == 2)
    # Reject malformed inputs before any record can be withheld.
    baseline = audit(manifest)
    sources = index_sources(register)
    screened = deepcopy(manifest)
    rejected = Counter()
    shared = Counter()
    checked = Counter()
    for segment in screened['segments']:
        clocks = {role: set() for role in ROLES}

        def review(stamp, role):
            checked[role] += 1
            source = sources.get(stamp['record'])
            failure = reason(source, role)
            if failure is not None:
                rejected[role + '/' + failure] += 1
                # Preserve receipt order and the latest update, even if it is now undated.
                stamp['record'] = None
            else:
                clocks[role].update(source['clock_groups'])

        if segment['clock'] is not None:
            review(segment['clock'], 'exposure')
        review(segment['radio']['receipt'], 'first_receipt')
        for encounter in segment['encounters']:
            for update in encounter['updates']:
                timing = update['timing']
                if timing is not None and timing['basis'] in TIMING:
                    review(timing, TIMING[timing['basis']])
        for a, b in combinations(ROLES, 2):
            if clocks[a] & clocks[b]:
                shared[a + '/' + b] += 1

    report = coverage(screened)
    before, after = baseline['counts'], report['manifest']['counts']
    require(before['windows'] == after['windows'] and before.get('duplicates', 0) == after.get('duplicates', 0))
    for k in ('nominal_windows', 'bounded_windows', 'two_stable_windows'):
        require(before[k] >= after[k])
    return screened, dict(checked=dict(checked), withheld=dict(rejected), shared_clock_segments=dict(shared),
                          original_bounded_windows=before['bounded_windows'], screened=report)


def source_audit(manifest, register):
    return screen_sources(manifest, register)[1]


def load(path):
    with path.open(encoding='utf-8-sig') as stream:
        return json.load(stream, object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def main(argv=None):
    parser = PrivateParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('register', type=Path)
    args = parser.parse_args(argv)
    try:
        result = source_audit(load(args.manifest), load(args.register))
        text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print('Invalid or unreadable manifest or timing register. Check both files locally.')
        return 1
    print(text)
    return 0 if not result['withheld'] and result['screened']['manifest']['complete_for_review'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
