"""Measure each stream at its first warning. Only the scorer receives the imposed shifts."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import fsum

from . import rooftop_distance
from .rooftop_direction import ARMS, percent
from .rooftop_manifest import require
from .rooftop_projection import displacement, dot, horizontal_normal, vector
from .rooftop_score import squared


FIXED = ('fixed_positive', 'fixed_nonpositive')
VARYING = ('varying_all_positive', 'varying_none_positive', 'varying_mixed')
UNAVAILABLE = ('vertical', 'rank_deficient')
GATES = ('ambiguous', 'unlinked', 'unfrozen', 'failed_screen', 'short_video_prefix',
         'no_bounded_window', 'no_track_window', 'eligible')
CLOSES = (6, 10, 14)
ORDER = ('earlier', 'same', 'none_through_warning')


def rank_two(determinant, count):
    """The trace of a sum of count unit-normal projectors is count."""
    require(2 <= count <= 12 and 0 <= 4*determinant <= count**2)
    q = Fraction(count, 2**52)**2
    return determinant*(1+q)**2 > q*count**2


def estimate(view, observations):
    """Return a failure reason or a fitted EN vector. Inputs use exact parsed fractions."""
    require(2 <= len(observations) <= 12)
    a = b = c = g = h = Fraction()
    for anchor, report in observations:
        require(len(anchor) == len(report) == 2 and view.inside(anchor))
        require(all(isinstance(x, (int, Fraction)) and type(x) is not bool for x in (*anchor, *report)))
        x, y = horizontal_normal(view, anchor)
        norm2 = x*x+y*y
        if not norm2:
            return 'vertical', None
        z = x*(report[0]-view.center[0])+y*(report[1]-view.center[1])
        a += x*x/norm2
        b += x*y/norm2
        c += y*y/norm2
        g += x*z/norm2
        h += y*z/norm2
    det = a*c-b*b
    require(a+c == len(observations))
    if not rank_two(det, len(observations)):
        return 'rank_deficient', None
    return None, ((c*g-b*h)/det, (a*h-b*g)/det)


def outcome(fit, shifts):
    """Only the scorer sees the shifts. Evaluate all applied directions for a varying course."""
    reason, value = fit
    require(2 <= len(shifts) <= 12 and all(len(s) == 2 and dot(s, s) > 0 for s in shifts))
    if reason is not None:
        require(reason in UNAVAILABLE and value is None)
        return reason
    require(value is not None)
    positive = sum(dot(value, s) > 0 for s in shifts)
    if all(s == shifts[0] for s in shifts):
        return FIXED[0] if positive else FIXED[1]
    return VARYING[0] if positive == len(shifts) else VARYING[1] if positive == 0 else VARYING[2]


def screen(link, frozen, issues, eligible, counts):
    """First failed eligibility check for each optical entry, before projection."""
    if link != 'independent':
        return link
    if frozen is not True:
        return 'unfrozen'
    if issues:
        return 'failed_screen'
    if not eligible:
        return 'short_video_prefix'
    if not counts['recorded_windows']:
        return 'no_bounded_window'
    if not counts['eligible_windows']:
        return 'no_track_window'
    return 'eligible'


def prefix(view, positions, blocks, arm):
    """Use only the slots in the screened windows up to the trigger."""
    observations, shifts, slots = [], [], []
    for j, pairs in enumerate(blocks):
        for bit, (projected, anchor) in pairs[arm].items():
            item = positions[4*j+bit]
            e, n, z = vector(item['enu_m'], 3)
            report = e, n
            if arm != 'control':
                de, dn = shift = displacement(vector(item['course_en'], 2), arm)
                report = e+de, n+dn
                shifts.append(shift)
            require(view.project((*report, z)) == projected)
            observations.append((anchor, report))
            slots.append(4*j+bit)
    return observations, shifts, tuple(slots)


def audit(view, positions, windows, gate, counts, *, observe_measurement=None):
    """Attach one outcome per stream using the verified Eq. (4) memberships."""
    require(len(windows) == 3 and len(positions) == 12 and gate in GATES)
    result = Counter({('gate', gate): 1})
    control = None
    for arm in ('control', *ARMS):
        first = None
        usable = warnings = 0
        for j, window in enumerate(windows):
            samples = list(window[arm].values())
            if len(samples) < 2:
                continue
            usable += 1
            if squared(samples, view.focal) < 25:
                continue
            warnings += 1
            if first is None:
                first = j
                result[arm, 'warned'] = result[arm, CLOSES[j]] = 1
                observations, shifts, slots = prefix(view, positions, windows[:j+1], arm)
                measured = rooftop_distance.estimate(view, observations)
                rooftop_distance.record(result, arm, measured, shifts)
                if observe_measurement is not None and measured[1] is not None:
                    observe_measurement((arm, measured[1], slots))
                result[arm, 'pairs', len(observations)] = 1
                if arm == 'control':
                    control = first
                else:
                    key = outcome(estimate(view, observations), shifts)
                    result[arm, key] = 1
                    result[arm, 'fixed' if len(set(shifts)) == 1 else 'varying'] = 1
                    order = ('none_through_warning' if control is None or control > j else
                             'same' if control == j else 'earlier')
                    result[arm, order] = 1
        if first is None:
            result[arm, 'quiet' if usable else 'no_usable'] = 1
        require(usable == counts[arm+'_usable'] and warnings == counts[arm+'_warnings'])
        require(not usable or gate == 'eligible')
    return result


def summarize(rows):
    """Aggregate only. A silent recording remains one entry in every scheduled rate."""
    total, groups = Counter(), (defaultdict(list), defaultdict(list))
    for flight, session, counts in rows:
        total.update(counts)
        groups[0][flight].append(counts)
        groups[1][session].append(counts)
    n = len(rows)
    gates = {key: total['gate', key] for key in GATES}
    require(sum(gates.values()) == n)
    result = dict(entries=n, screening=gates)
    for arm in ('control', *ARMS):
        def bins(keys):
            return {k: total[arm, k] for k in keys}
        report = result[arm] = bins(('no_usable', 'quiet', 'warned'))
        require(sum(report.values()) == n)
        w = report['warned']
        report['first_close_s'] = bins(CLOSES)
        require(sum(report['first_close_s'].values()) == w)
        report['prefix_pairs'] = {i: total[arm, 'pairs', i] for i in range(2, 13)}
        require(sum(report['prefix_pairs'].values()) == w)
        report['transverse'] = rooftop_distance.summarize(total, arm)
        if arm == 'control':
            continue
        outcomes = bins(FIXED+VARYING+UNAVAILABLE)
        order = bins(ORDER)
        courses = bins(('fixed', 'varying'))
        require(all(sum(d.values()) == w for d in (outcomes, order, courses)))
        defined = sum(outcomes[key] for key in FIXED)
        require(defined <= courses['fixed'] and sum(outcomes[key] for key in VARYING) <= courses['varying'])
        positive = outcomes['fixed_positive']

        def mean(group):
            return (fsum(percent(sum(row[arm, 'fixed_positive'] for row in entries), len(entries))
                         for entries in group.values())/len(group) if group else None)

        report.update(shifts_at_warning=courses, sign=outcomes, control_order=order,
                      fixed_fits=defined, fixed_positive_pct=dict(
                          per_entry=percent(positive, n), per_warning=percent(positive, w),
                          per_fixed_fit=percent(positive, defined),
                          per_entry_equal_flight=mean(groups[0]), per_entry_equal_session=mean(groups[1])))
    return result
