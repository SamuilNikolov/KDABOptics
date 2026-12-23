"""Rank development candidates before the separate analytical confirmation."""
from . import check_joint_controls,check_joint_sensitivity
from .check_archive import METRICS,rows

CANDIDATES = ('joint5','joint4','joint_soft','joint3')
POSITIVE = (('lateral',25),('up',15),('az45',25))


def rank(controls,stations):
    results = []
    for m in CANDIDATES:
        negative = [a for a in controls if a['policy']==m and a['scope']=='all']
        doses = [a for a in stations if a['method']==m]
        radial = [a for a in doses if a['direction']=='radial' and int(a['metres'])==150]
        selected = [a for a in doses if (a['direction'],int(a['metres'])) in POSITIVE]
        if len(negative)!=15 or len(radial)!=16 or len(selected)!=48:
            raise ValueError('incomplete development panels')
        e = max(float(a['episodes_per_hour']) for a in negative)
        v = max(float(a['active_fraction']) for a in negative)
        r = max(int(a['raw'])/int(a['windows']) for a in radial)
        # A ratio of one is the limit for each research screen. If none
        # qualify keep the least severe violation as a research comparator.
        risk = max(e/.5,v/.001,r/.05)
        results.append(dict(method=m,worst_episodes_hour=e,worst_active_fraction=v,
            worst_radial_fraction=r,eligible=risk<=1.,excess=max(0.,risk-1.),
            prompt=sum(int(a['by_2s']) for a in selected),
            accurate_changes=sum(int(a['optical_5m']) for a in selected)))
    return sorted(results,key=lambda r:(r['excess'],-r['prompt'],-r['accurate_changes'],
                                          CANDIDATES.index(r['method'])))


def selection(root=METRICS):
    check_joint_controls.verify(root)
    check_joint_sensitivity.verify(root)
    return rank(rows(root/'joint_875'/'summary.csv'),rows(root/'joint_876'/'summary.csv'))


if __name__=='__main__':
    for candidate in selection():
        print(candidate)
