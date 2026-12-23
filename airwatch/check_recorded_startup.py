"""Check provisional policies against the established short-track baselines."""
from hashlib import sha256
from itertools import product
import json

from .check_archive import METRICS,rows
from .check_delivery import archive
from .check_recorded_region import CASES,STATES,reconcile,verify as verify_region
from .check_startup import POLICIES


def compare(data,changes,original,clips,repeats):
    n = reconcile(data,clips,repeats,POLICIES)
    ref = {(r['scope'],r['case'],r['method']):r for r in original}
    index = {(r['scope'],r['case'],r['method']):r for r in data}
    for (s,c,m),r in index.items():
        if m in POLICIES[:3]:
            if r!=ref[s,c,m]:
                raise ValueError('original counts or intervals changed')
            continue
        base = index[s,c,'nominal']
        if any(r[k]!=base[k] for k in (*STATES,'settled_samples',
                                      'late_error_m_p50','late_truth_m_p50')):
            raise ValueError('provisional policy changed optical exposure')
        if m!='immediate':
            prev = index[s,c,POLICIES[POLICIES.index(m)-1]]
            if int(r['raw'])>int(prev['raw']) or int(r['early'])>int(prev['early']):
                raise ValueError('non-nested provisional responses')
    expected = set(product(CASES,POLICIES,('nominal','minimum')))
    for row in changes:
        key = c,m,b = row['case'],row['method'],row['reference']
        if key not in expected:
            raise ValueError('wrong change panel')
        expected.remove(key)
        both,gain,loss,earlier,later = [int(row[k]) for k in ('both','gained','lost','earlier','later')]
        total = int(row['windows'])
        if (total!=len(clips)*repeats or min(both,gain,loss,earlier,later)<0 or both+gain+loss>total
                or earlier+later>both or int(row['extra_s_n'])!=both
                or m==b and (gain+loss+earlier+later)
                or both+gain!=int(index['all',c,m]['paired']) or both+loss!=int(index['all',c,b]['paired'])
                or both and not -9.<float(row['extra_s_p50'])<=float(row['extra_s_p95'])<9.
                or not both and (row['extra_s_p50'] or row['extra_s_p95'])):
            raise ValueError('inconsistent paired gains')
    if expected:
        raise ValueError('missing change panel')
    return n


def verify(root=METRICS):
    verify_region(root)
    meta,ref = archive(root,'recorded_region_848')
    manifest,data = archive(root,'recorded_startup_854')
    p = manifest['plan']
    expected = sha256(json.dumps(meta['plan'],sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if (p['experiment']!='recorded_startup854' or p['baseline']!=expected or tuple(p['methods'])!=POLICIES
            or any(p[k]!=meta['plan'][k] for k in ('cases','repeats','bound','multiplier','split'))):
        raise ValueError('wrong image study')
    n = compare(data,rows(root/'recorded_startup_854'/'changes.csv'),ref,p['clips'],p['repeats'])
    if n!=20160 or n!=manifest['windows']:
        raise ValueError('incomplete startup comparison')
    return n


if __name__=='__main__':
    print('Verified recorded startup comparisons',verify())
