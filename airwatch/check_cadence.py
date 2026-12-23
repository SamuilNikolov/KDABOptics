"""Offline integrity checks for the published irregular report-rate study."""
from collections import Counter,defaultdict
from math import isfinite

from .check_archive import METRICS,read,rows,verify_files


def verify(root=METRICS):
    folder = root/'cadence_836'
    verify_files(folder)
    plan = read(folder/'manifest.json')['plan']
    if (plan['rates']!=[1,2,5,10] or plan['repeats']!=12 or len(plan['clips'])!=24
            or len(set(plan['cases']))!=13):
        raise ValueError('wrong design')
    scopes = [Counter(part) for part in zip(*(k.rsplit('_',2) for k in plan['clips']),strict=True)]
    groups = defaultdict(dict)
    for r in rows(folder/'summary.csv'):
        key = int(r['hz']),int(r['setting']),r['case']
        if r['scope'] in groups[key]:
            raise ValueError('duplicate scope')
        groups[key][r['scope']] = r
        for field in ('alert_s','uncorrected_s','gap_s','recovery_s','error_m'):
            n = int(r[field+'_n'])
            values = [r[field+'_p50'],r[field+'_p95']]
            if not 0<=n<=int(r['windows']) or any(bool(v)!=bool(n) for v in values):
                raise ValueError('invalid conditional sample count')
            if n and not (0<=float(values[0])<=float(values[1]) and isfinite(float(values[1]))):
                raise ValueError('invalid conditional percentiles')
        if int(r['alert_s_n'])>min(int(r['uncorrected_s_n']),int(r['windows'])-int(r['no_evidence'])):
            raise ValueError('unexpected guarded count')
    if set(groups)!={(h,s,c) for h in plan['rates'] for s in {h,5} for c in plan['cases']}:
        raise ValueError('incorrect arm inventory')
    total = 0
    for group in groups.values():
        top = group['all']
        if set(group)!={'all'}.union(*scopes) or int(top['windows'])!=288:
            raise ValueError('scope mismatch')
        total += int(top['windows'])
        for counts in scopes:
            if any(int(group[s]['windows'])!=12*n for s,n in counts.items()):
                raise ValueError('incomplete strata')
            for field in ('windows','prior','no_evidence','pre_alarm','wrong_link','unverified_link',
                          'late_alarm','alert_s_n','uncorrected_s_n','gap_s_n','recovery_s_n','error_m_n'):
                if sum(int(group[s][field]) for s in counts)!=int(top[field]):
                    raise ValueError('counts do not reconcile')
    return total


if __name__=='__main__':
    print('Verified cadence windows',verify())
