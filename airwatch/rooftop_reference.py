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


def resolve(interval):
    """The tolerance is closed. An interval touching it from outside remains unresolved."""
    lo, hi = interval
    require(exact(lo) and exact(hi) and lo <= hi)
    if -LIMIT_M <= lo and hi <= LIMIT_M:
        return 'within'
    if hi < -LIMIT_M or LIMIT_M < lo:
        return 'outside'
    return None


def assess(measurement, references):
    """Use one independent horizontal position and simultaneous radius per original pair.

    Pass None for a missing reference. Never drop a pair in order to score the rest.
    Reported positions and imposed changes have no role in this error calculation.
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
        return 'missing_reference'
    result = resolve(measurement.reference_error(positions, radii))
    if result is not None:
        return result
    return 'boundary_with_radius' if any(radii) else 'boundary_without_radius'


def bounds(counts, *, entries, warnings, measurements):
    """Count limits on this sample, conditional on simultaneous bounds and frozen axes."""
    require(set(counts) <= set(STATES))
    values = {k: counts.get(k, 0) for k in STATES}
    require(all(type(x) is int and x >= 0 for x in (entries, warnings, measurements, *values.values())))
    require(entries >= warnings >= measurements == sum(values.values()))
    qualified = measurements-values['missing_reference']
    lower = values['within']
    upper = measurements-values['outside']

    def limits(n, top):
        require(0 <= lower <= top <= n)
        return dict(lower_count=lower, upper_count=top, denominator=n) if n else None

    return dict(counts=values, missing_estimate=warnings-measurements,
                per_entry=limits(entries, upper), per_warning=limits(warnings, upper),
                per_estimate=limits(measurements, upper),
                per_complete_reference=limits(qualified, qualified-values['outside']))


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
            state = assess(measurement, [aligned[i] for i in slots])
            totals[trial.split, arm][state] += 1
    require(not index)
    result = {}
    for split, data in paired.items():
        first = data['first_sign']
        require(sizes[split] == first['entries'])
        result[split] = {
            arm: bounds(totals[split, arm], entries=first['entries'], warnings=first[arm]['warned'],
                        measurements=first[arm]['transverse']['available'])
            for arm in ('control', *ARMS)}
    return result
