"""Recover the timing sensitivity to control selection from published counts alone."""
from fractions import Fraction

from .projection_true_time_joint import JOINT, ROOT, check, margins, read


# Estimated timing before and after the age increase, then exact timing in the same order.
ORDER = (('estimated', 'before', 'shared'), ('estimated', 'after', 'late100'),
         ('exact', 'before', 'shared'), ('exact', 'after', 'late100'))


def require(ok):
    if not ok:
        raise ValueError('incompatible control and displacement counts')


def change(values):
    a, b, c, d = values
    return (d-c)-(b-a)


def raw_bounds(n, control, new, matched, retained_control, retained_new, warned):
    """Bound retained raw warnings by allocating warnings shared with the control."""
    require(0 <= matched <= n and 0 <= retained_control <= min(control, matched))
    require(0 <= control-retained_control <= n-matched)
    require(0 <= retained_new <= matched-retained_control)
    require(0 <= new-retained_new <= n-matched-(control-retained_control))
    both = warned-new
    require(0 <= both <= control)
    return (retained_new+max(0, both-(control-retained_control)),
            retained_new+min(both, retained_control))


def decompose(matched, quiet, total, choice):
    """Change denominator first. The second term adds outcomes on omitted windows."""
    require(0 < quiet <= matched)
    require(all(0 <= b <= quiet and 0 <= a-b <= matched-quiet
                for a,b in zip(total, choice, strict=True)))
    a, b = change(total), change(choice)
    denominator = Fraction(100*b, matched)-Fraction(100*b, quiet)
    additional = Fraction(100*(a-b), matched)
    return dict(quiet_pp=Fraction(100*b, quiet), matched_pp=Fraction(100*a, matched),
                denominator_pp=denominator, additional_pp=additional)


def recover():
    joint = check(read(JOINT))
    timing = {(r['axis'], int(r['shift_m']), r['clock']): r
              for r in read(ROOT/'projection_true_time.csv')}
    age = {(r['axis'], int(r['shift_m']), r['scope']): r
           for r in read(ROOT/'projection_true_time_age.csv')}
    require(len(timing) == 10 and len(age) == 9)
    ctrl = age['control', 0, 'matched']
    matched = int(ctrl['estimated_n'])
    quiet = joint['control', 0, 'quiet', 'quiet']
    out = {}
    for axis in ('along', 'right'):
        for m in (-25, 25):
            full = age[axis, m, 'matched']
            part = age[axis, m, 'quiet']
            for rule in ('estimated', 'exact'):
                require(int(ctrl[rule+'_n']) == int(full[rule+'_n']) == matched)
                require(int(part[rule+'_n']) == quiet)
                require(all(x >= y >= 0 for x,y in zip(margins(full,rule), margins(part,rule))))
            total, choice, bounds = [], [], []
            for rule, when, clock in ORDER:
                field = rule+'_'+when
                u = timing['control', 0, clock]
                s = timing[axis, m, clock]
                sizes = {int(row[rule+'_'+col]) for row in (u,s) for col in ('scored','eligible')}
                require(len(sizes) == 1)
                n = sizes.pop()
                c, a, b = int(ctrl[field]), int(full[field]), int(part[field])
                require(0 <= a-b <= matched-quiet-c)
                bounds.append(raw_bounds(n, int(u[rule+'_warned']), int(s[rule+'_event']),
                                         matched, c, a, int(s[rule+'_warned'])))
                total.append(a)
                choice.append(b)
            parts = decompose(matched, quiet, total, choice)
            for tag, row in [('matched_pp',full),('quiet_pp',part)]:
                require(round(float(parts[tag]), 6) == float(row['pooled_pp']))
            extremes = tuple(change([bounds[j][idx] for j,idx in enumerate(order)])
                             for order in [(0,1,1,0), (1,0,0,1)])
            out[axis, m] = dict(matched=matched, quiet=quiet, all_new=total, quiet_new=choice,
                                omitted_new=[a-b for a,b in zip(total,choice)], bounds=bounds,
                                raw_contrast=extremes, **parts)
    return out


if __name__ == '__main__':
    for key, row in recover().items():
        print(key, 'new warning contrast (pp), quiet then matched',
              round(float(row['quiet_pp']), 4), round(float(row['matched_pp']), 4),
              'raw warning contrast (counts)', row['raw_contrast'])
