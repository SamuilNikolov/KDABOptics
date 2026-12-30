"""Count timing opportunities on a private rooftop manifest, without reading any positions."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from math import fsum
from pathlib import Path

from .rooftop_manifest import audit, require, unique_pairs


@dataclass(frozen=True)
class History:
    flight: str
    session: str
    link: str
    nominal: int
    bounded: int

    def __post_init__(self):
        require(type(self.nominal) is int and type(self.bounded) is int
                and 0 <= self.bounded <= self.nominal <= 3
                and self.link in ('independent', 'ambiguous', 'unlinked'))


def rates(samples):
    """Mean of within-group fractions. Every marked encounter schedules three windows."""
    if not samples:
        return dict(groups=0, window_pct=None, complete_pct=None)
    window = fsum(sum(x)/(3*len(x)) for x in samples)
    full = fsum(x.count(3)/len(x) for x in samples)
    return dict(groups=len(samples), window_pct=100*window/len(samples),
                complete_pct=100*full/len(samples))


def support(rows, field):
    values = []
    flights, sessions = defaultdict(list), defaultdict(list)
    for row in rows:
        n = getattr(row, field)
        values.append(n)
        flights[row.flight].append(n)
        sessions[row.session].append(n)
    pooled = rates([values] if values else [])
    del pooled['groups']
    return dict(windows=sum(values), by_count=[values.count(i) for i in range(4)], pooled=pooled,
                equal_flight=rates(list(flights.values())),
                equal_session=rates(list(sessions.values())))


def summarize(rows):
    """Only optical entries. Preserve unresolved links even when all windows pass."""
    rows = tuple(rows)
    transitions = [[0]*4 for _ in range(4)]
    links = {k: [0]*4 for k in ('independent', 'ambiguous', 'unlinked')}
    for row in rows:
        transitions[row.nominal][row.bounded] += 1
        links[row.link][row.bounded] += 1
    return dict(optical_encounters=len(rows), scheduled_windows=3*len(rows),
                nominal=support(rows, 'nominal'), bounded=support(rows, 'bounded'),
                nominal_to_bounded=transitions, bounded_by_link=links)


def coverage(manifest):
    rows = defaultdict(list)
    radio_only = Counter()

    def collect(segment, encounter, result):
        split = segment['split']
        if result is None:
            require(encounter['link'] == 'radio_only')
            radio_only[split] += 1
        else:
            require(result['windows'] == 3)
            rows[split].append(History(encounter['flight'], segment['session'], encounter['link'],
                                       result['nominal_windows'], result['bounded_windows']))

    report = audit(manifest, observe=collect)
    groups = defaultdict(list)
    for s in manifest['segments']:
        groups[s['split']].append(s)
    summary = {}
    totals = Counter()
    for split, segments in groups.items():
        result = summarize(rows[split])
        result.update(recordings=len(segments), sessions=len({s['session'] for s in segments}),
                      flights=len({e['flight'] for s in segments for e in s['encounters']}),
                      radio_only=radio_only[split])
        totals.update(optical_encounters=result['optical_encounters'], radio_only=radio_only[split],
                      windows=result['scheduled_windows'], nominal_windows=result['nominal']['windows'],
                      bounded_windows=result['bounded']['windows'])
        summary[split] = result
    require(all(report['counts'][key] == value for key, value in totals.items()))
    # Do not release a split table when the same group appears on both sides.
    return dict(manifest=report, by_split=None if report['split_conflicts'] else summary)


def reject_constant(_):
    raise ValueError('invalid number')


class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(1, 'Invalid arguments. See --help for the required inputs.\n')


def main(argv=None):
    parser = PrivateParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args(argv)
    try:
        with args.manifest.open(encoding='utf-8-sig') as source:
            data = json.load(source, object_pairs_hook=unique_pairs, parse_constant=reject_constant)
        result = coverage(data)
        text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print('Invalid or unreadable manifest. Verify the schema, ordering and units locally.')
        return 1
    print(text)
    return 0 if result['manifest']['complete_for_review'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
