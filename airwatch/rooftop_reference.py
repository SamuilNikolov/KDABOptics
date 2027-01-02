"""Evaluate a frozen transverse estimate against independent report-epoch reference bounds."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction

from .rooftop_direction import ARMS
from .rooftop_distance import Measurement, exact
from .rooftop_manifest import fields, integer, label, number, require, span
from .rooftop_projection import vector


LIMIT_M = 5
STATES = ('within', 'outside', 'boundary_with_radius', 'boundary_without_radius', 'missing_reference')
RANKS = ('measured', 'zero', 'tie', 'unresolved_with_radius', 'unresolved_without_radius', 'missing_reference')


def resolve(interval):
    """The tolerance is closed. An interval touching it from outside remains unresolved."""
    lo, hi = interval
    require(exact(lo) and exact(hi) and lo <= hi)
    if -LIMIT_M <= lo and hi <= LIMIT_M:
        return 'within'
    if hi < -LIMIT_M or LIMIT_M < lo:
        return 'outside'
    return None


@dataclass(frozen=True)
class Decision:
    """Only categorical results are needed to bound the number of strict wins."""
    tolerance: str
    rank: str
    possible_win: bool
    possible_joint: bool


def decide(distance, error, *, has_radius):
    """Compare D and zero to the same target D-e. The supplied radius is already in e."""
    a, b = distance
    require(exact(a) and exact(b) and a <= b and type(has_radius) is bool)
    if error is None:
        # Withhold the comparison. An exactly zero estimate can never beat itself.
        possible = a != 0 or b != 0
        return Decision('missing_reference', 'missing_reference', possible, possible)
    tolerance = resolve(error)
    if tolerance is None:
        tolerance = 'boundary_with_radius' if has_radius else 'boundary_without_radius'
    lo, hi = error

    # Squared error of zero minus squared error of the measurement is D(D-2e).
    if a == b == 0 or a == b == 2*lo == 2*hi:
        rank = 'tie'
    elif (a > 0 and a > 2*hi) or (b < 0 and b < 2*lo):
        rank = 'measured'
    elif (a > 0 and b < 2*lo) or (b < 0 and a > 2*hi):
        rank = 'zero'
    else:
        rank = 'unresolved_with_radius' if has_radius else 'unresolved_without_radius'

    def possible(low, high):
        return low <= high and ((b > 0 and b > 2*low) or (a < 0 and a < 2*high))

    return Decision(tolerance, rank, possible(lo, hi), possible(max(lo, -LIMIT_M), min(hi, LIMIT_M)))


def compare(measurement, references):
    """Use one independent horizontal position and simultaneous radius per original pair.

    Pass None for a missing reference. Never drop a pair in order to score the rest.
    Reported positions enter the ranking only through the frozen measurement.
    """
    require(isinstance(measurement, Measurement))
    n = len(measurement.normals)
    require(2 <= n <= 12 and len(references) == n)
    positions, radii = [], []
    for item in references:
        if item is None:
            continue
        point, radius = item
        require(len(point) == 2 and all(exact(x) for x in point))
        require(exact(radius) and radius >= 0)
        positions.append(point)
        radii.append(radius)
    if len(positions) != n:
        return decide(measurement.distance, None, has_radius=False)
    interval = measurement.reference_error(positions, radii)
    return decide(measurement.distance, interval, has_radius=any(radii))


def assess(measurement, references):
    """Retain the original tolerance-only interface."""
    return compare(measurement, references).tolerance


def denominators(lower, upper, qualified_upper, *, entries, warnings, measurements, qualified):
    """Keep warnings without a defined estimate separate from missing references."""
    require(0 <= qualified <= measurements <= warnings <= entries)
    require(0 <= upper-qualified_upper <= measurements-qualified)

    def limits(n, top):
        require(0 <= lower <= top <= n)
        return dict(lower_count=lower, upper_count=top, denominator=n) if n else None

    return dict(per_entry=limits(entries, upper), per_warning=limits(warnings, upper),
                per_estimate=limits(measurements, upper),
                per_complete_reference=limits(qualified, qualified_upper))


def bounds(counts, *, entries, warnings, measurements):
    """Count limits on this sample, conditional on simultaneous bounds and frozen axes."""
    require(set(counts) <= set(STATES))
    values = {k: counts.get(k, 0) for k in STATES}
    require(all(type(x) is int and x >= 0 for x in (entries, warnings, measurements, *values.values())))
    require(entries >= warnings >= measurements == sum(values.values()))
    qualified = measurements-values['missing_reference']
    rates = denominators(values['within'], measurements-values['outside'], qualified-values['outside'],
                         entries=entries, warnings=warnings, measurements=measurements, qualified=qualified)
    return dict(counts=values, missing_estimate=warnings-measurements, **rates)


def summarize(decisions, *, entries, warnings, measurements):
    """Give limits for each criterion and the intersection on the same estimates."""
    tolerance, ranking = Counter(), Counter()
    win = joint = both = missing_possible = 0
    for d, n in decisions.items():
        require(isinstance(d, Decision) and type(n) is int and n >= 0)
        require(d.tolerance in STATES and d.rank in RANKS)
        missing = d.rank == 'missing_reference'
        require(missing == (d.tolerance == 'missing_reference'))
        require(type(d.possible_joint) is bool and type(d.possible_win) is bool)
        if d.rank in ('measured', 'zero', 'tie'):
            require(d.possible_win == (d.rank == 'measured'))
        if d.possible_joint:
            require(d.possible_win and d.tolerance != 'outside')
        if missing or d.tolerance == 'within':
            require(d.possible_joint == d.possible_win)
        tolerance[d.tolerance] += n
        ranking[d.rank] += n
        win += n*d.possible_win
        joint += n*d.possible_joint
        both += n*(d.tolerance == 'within' and d.rank == 'measured')
        missing_possible += n*(missing and d.possible_win)
    result = bounds(tolerance, entries=entries, warnings=warnings, measurements=measurements)
    sizes = dict(entries=entries, warnings=warnings, measurements=measurements,
                 qualified=measurements-ranking['missing_reference'])
    result['closer_than_zero'] = dict(counts={k: ranking[k] for k in RANKS},
                                      **denominators(ranking['measured'], win, win-missing_possible, **sizes))
    result['within_and_closer'] = denominators(both, joint, joint-missing_possible, **sizes)
    return result


@dataclass(frozen=True, repr=False)
class FrozenEntry:
    """Private, in memory only. No raw image data or reference positions."""
    split: str
    identity: tuple
    aircraft: str | None
    entry_us: int
    bindings: tuple
    measurements: tuple


def freeze(split, row, encounter, reports, measurements):
    """Call only after the track, schedule and projected report keys have been checked."""
    epochs = {p.key: p.state for p in reports}
    bindings = tuple(None if p is None or p['enu_m'] is None else (p['key'], epochs[p['key']])
                     for p in row['positions'])
    require(len(bindings) == 12 and len({arm for arm, _, _ in measurements}) == len(measurements))
    for arm, value, slots in measurements:
        require(arm in ('control', *ARMS) and len(slots) == len(value.normals))
        require(tuple(sorted(set(slots))) == slots)
        require(all(0 <= i < 12 and bindings[i] and bindings[i][1] is not None for i in slots))
    return FrozenEntry(split, (row['recording'], row['flight']), encounter['aircraft'],
                       encounter['entry_us'], bindings, tuple(measurements))


DECLARATIONS = ('independent_association', 'independent_positions', 'independent_timing',
                'registered_in_camera_frame', 'simultaneous_bounds')


def align(record, trial):
    """Reject inconsistent supplied positions, even those outside a warning prefix."""
    if record is None:
        return [None]*12
    require(integer(record['entry_us']) == trial.entry_us)
    require(label(record['aircraft']) == trial.aircraft)
    label(record['source'])
    label(record['aircraft_point'])
    require(all(record[key] is True for key in DECLARATIONS))
    slots = record['slots']
    require(type(slots) is list and len(slots) == 12)
    aligned = []
    for item, expected in zip(slots, trial.bindings, strict=True):
        if item is None:
            aligned.append(None)
            continue
        fields(item, 'key epoch_us en_m radius_m')
        require((label(item['key']), span(item['epoch_us'])) == expected)
        radius = Fraction(str(number(item['radius_m'])))
        require(radius >= 0)
        aligned.append((vector(item['en_m'], 2), radius))
    return aligned


def review(document, frozen, paired):
    """Join a separate reference file to completed runs. Return aggregate bounds by split."""
    fields(document, 'version entries')
    require(integer(document['version']) == 1 and type(document['entries']) is list)
    index = {}
    for record in document['entries']:
        fields(record, 'recording flight aircraft entry_us source aircraft_point slots ' + ' '.join(DECLARATIONS))
        identity = label(record['recording']), label(record['flight'])
        require(identity not in index)
        index[identity] = record

    totals, seen = defaultdict(Counter), set()
    sizes = Counter()
    for trial in frozen:
        require(trial.split in paired and trial.identity not in seen)
        seen.add(trial.identity)
        sizes[trial.split] += 1
        aligned = align(index.pop(trial.identity, None), trial)
        for arm, measurement, slots in trial.measurements:
            state = compare(measurement, [aligned[i] for i in slots])
            totals[trial.split, arm][state] += 1
    require(not index)
    result = {}
    for split, data in paired.items():
        first = data['first_sign']
        require(sizes[split] == first['entries'])
        result[split] = {
            arm: summarize(totals[split, arm], entries=first['entries'], warnings=first[arm]['warned'],
                           measurements=first[arm]['transverse']['available'])
            for arm in ('control', *ARMS)}
    return result
