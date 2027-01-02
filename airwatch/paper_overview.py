"""Read the three main comparisons from the public aggregates without a replay."""
from math import isclose

from . import projection_vector_schedule as schedule
from .projection_vector_first import frequency, read


def require(ok):
    if not ok:
        raise ValueError('inconsistent manuscript comparison')


def one(rows, **filters):
    matches = [r for r in rows if all(r[k] == str(v) for k, v in filters.items())]
    require(len(matches) == 1)
    return matches[0]


def windows(rows, counts):
    """Match the recording table to the joint frequency of three-window outcomes."""
    for (axis, m), counter in zip(schedule.ARMS, counts, strict=True):
        row = one(rows, profile='guarded', clock='shared', axis=axis, shift_m=m)
        require(frequency(row['windows']) == 3*counter['scheduled'])
        require(frequency(row['matched']) == frequency(row['usable']) == counts[0]['blocks_usable'])
        require(frequency(row['matched_control']) == counts[0]['blocks_warned'])
        for source, key in [('warnings', 'blocks_warned'), ('matched_warnings', 'blocks_warned'),
                            ('gained_alerts', 'blocks_new'), ('lost_alerts', 'blocks_cleared')]:
            require(frequency(row[source]) == counter[key])


def compare_age(rows, control):
    row = one(rows, profile='guarded', clock='shared', lag_ms=100)
    matched, both = frequency(row['matched']), frequency(row['both'])
    require(matched == control['blocks_usable'] and frequency(row['original']) == control['blocks_warned'])
    require(frequency(row['different_mask']) == 0)
    changed = 0
    for side in ('older', 'rearward'):
        n = frequency(row[side+'_only'])
        require(frequency(row[side]) == both+n)
        changed += n
    require(changed == frequency(row['changed']) and matched == both+changed+frequency(row['neither']))
    return changed


def model(ideal, timing):
    """Check the mean probability and its complement, not a count of correct flights."""
    conditions = dict(lag_ms=100, receipts=12, schedule='received', coordinates='xyz', contrast='velocity')
    row = one(ideal, **conditions)
    n = frequency(row['sequences'])
    require(n == frequency(row['passages'])*frequency(row['draws']))
    p = float(row['correct_pct_mean'])
    require(50 <= p <= 100 and isclose(p, 100*(1-float(row['mean_error'])), rel_tol=0, abs_tol=5.1e-10))
    for shared in ('0.0', '0.5', '1.0'):
        check = one(timing, **conditions, sd_ms=100, shared_variance=shared)
        require(all(check[k] == row[k] for k in ('passages', 'draws', 'sequences', 'empty', 'observations')))
        require(check['position_pct_mean'] == row['correct_pct_mean'])
    return n, p


def overview():
    counts, *_ = schedule.summarize(read(schedule.TABLE), read(schedule.GROUPS))
    windows(read('report_projection'), counts)
    c, f, r = counts
    n, usable, warned = c['scheduled'], c['blocks_usable'], c['blocks_warned']
    changed = compare_age(read('projection_age_equivalence'), c)
    sequences, probability = model(read('projection_ideal'), read('projection_time_information'))

    def signs(label, arm):
        k, w = arm['C'], arm['any_warning']
        return (f'{label} shifts gave the correct sign at {k:,}/{w:,} first warnings ({100*k/w:.2f}%) '
                f'and a warning with the correct sign in {k:,}/{n:,} replays ({100*k/n:.2f}%).')

    return '\n'.join([
        'Nine simulated development passages with repeated report histories',
        f'Of {3*n:,} windows, {usable:,} were usable and {warned:,} warned without a shift.',
        f"Among {usable-warned:,} quiet windows, a 25 m shift triggered {f['blocks_new']:,} new warnings "
        f"forward and {r['blocks_new']:,} rightward.",
        signs('Forward', f), signs('Rightward', r),
        '\n100 ms of added age versus a rearward shift proportional to speed',
        f'At fixed exposures, {changed}/{usable:,} warning decisions differed.',
        f'Using positions alone with equal priors, the ideal observer had a {probability:.2f}% probability '
        f'of a correct decision averaged over {sequences:,} schedules of 12 reports.',
    ])


if __name__ == '__main__':
    print(overview())
