"""Reconcile step decisions and conditional accuracy against the matched cadence archive."""
from hashlib import sha256
import json

from .check_archive import METRICS,read,rows,verify_files
from .check_cadence import verify as check_reference


def verify(root=METRICS):
    check_reference(root)
    base = root/'cadence_836'
    folder = root/'steps_837'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    source = read(base/'manifest.json')['plan']
    encoded = json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if manifest['plan']['source']!=sha256(encoded).hexdigest():
        raise ValueError('mismatched source campaign')
    ref = {(r['scope'],r['hz'],r['case']):r for r in rows(base/'summary.csv')
           if r['hz']==r['setting'] and r['case'] not in ('silence','no_fix')}
    decisions = {}
    for item in rows(folder/'decisions.csv'):
        scope,hz,order,case = (item[k] for k in ('scope','hz','order','case'))
        key = scope,hz,order,case
        if key in decisions:
            raise ValueError('duplicate decision group')
        decisions[key] = item
        if scope not in ('positive','negative'):
            baseline = ref[scope,hz,case]
            for left,right in (('baseline','alert_s_n'),('windows','windows'),('baseline_prior','prior'),
                               ('baseline_no_evidence','no_evidence'),('baseline_pre','pre_alarm')):
                if item[left]!=baseline[right]:
                    raise ValueError('matched reference counts differ')
        n = {k:int(item[k]) for k in ('windows','both','neither','baseline_only','guarded_only',
                                     'either','baseline','guarded','eligible','peak','support',
                                     'guarded_support','optical_available','guarded_delay_s_n')}
        if (n['both']+n['baseline_only']!=n['baseline'] or n['both']+n['guarded_only']!=n['guarded']
                or n['either']!=n['baseline']+n['guarded_only'] or n['windows']!=n['either']+n['neither']
                or n['guarded_delay_s_n']!=n['guarded'] or n['guarded']>n['peak'] or min(n.values())<0
                or not n['guarded_support']<=n['support']<=n['optical_available']<=n['peak']<=n['windows']):
            raise ValueError('inconsistent decision partitions')
    expected = {(s,h,m,c) for s,h,c in ref for m in ('1','2')}
    expected |= {(s,h,m,c) for _,h,m,c in expected for s in ('positive','negative')}
    if set(decisions)!=expected:
        raise ValueError('incomplete decisions')
    total = 0
    for (scope,h,m,c),r in decisions.items():
        if scope!='all':
            continue
        total += int(r['windows'])
        for field in ('windows','peak','guarded','either','eligible','verified_support','within_5m'):
            if r[field] and int(r[field])!=sum(int(decisions[s,h,m,c][field]) for s in ('positive','negative')):
                raise ValueError('repeat parity does not reconcile')
    required = {k for k in expected if k[0] in ('all','positive','negative')
                and k[-1] not in ('clean','noisy','drift2')}
    for a in rows(folder/'accuracy.csv'):
        key = tuple(a[k] for k in ('scope','hz','order','case'))
        required.remove(key)
        r = decisions[key]
        if (a['windows']!=r['windows'] or a['aligned']!=r['aligned'] or a['vector_error_m_n']!=r['aligned']
                or a['linked_plane_m_n']!=r['optical_aligned'] or a['verified_support']!=r['verified_support']
                or a['supported_plane_m_n']!=r['verified_support']
                or not 0<=int(a['inside_nominal_95'])<=int(r['aligned'])<=int(r['eligible'])):
            raise ValueError('conditional measurement counts differ')
    if required or total!=25344 or total!=manifest['windows']:
        raise ValueError('incomplete measurement archive')
    return total


if __name__=='__main__':
    print('Verified paired step fits',verify())
