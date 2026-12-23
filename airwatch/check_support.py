"""Reconcile the stricter optical support screen with phase-study counts offline."""
from hashlib import sha256
import json

from .check_archive import METRICS,read,rows,verify_files
from .check_phase import verify as verify_phase


def reconcile(source,screened):
    def key(r):
        return r['hz'],r['condition'],r['case']
    refs = {key(r):r for r in source if r['case'] not in ('noisy','drift2')}
    n = 0
    for r in screened:
        if key(r) not in refs:
            raise ValueError('duplicate or unrecognized screen result')
        ref = refs.pop(key(r))
        if any(int(r[k])!=int(ref[s]) for k,s in
               [('windows','windows'),('quiet','adaptive_quiet'),('aligned','adaptive_paired'),
                ('original','adaptive_supported')]):
            raise ValueError('changed original cohort')
        old,new = int(r['original']),int(r['supported'])
        loss = [int(r[k]) for k in ('weak_projected_step','weak_optical_step','direction_or_size_conflict')]
        a,b = int(r['original_5m']),int(r['supported_5m'])
        if min(loss)<0 or old-new!=sum(loss) or not (0<=b<=new and b<=a<=old
             and a-b<=old-new and a<=int(ref['adaptive_5m'])):
            raise ValueError('inconsistent screen or error counts')
        n += int(r['windows'])
    if refs:
        raise ValueError('missing screen arms')
    return n


def verify(root=METRICS):
    verify_phase(root)
    source = root/'phase_840'
    folder = root/'support_840'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = json.dumps(read(source/'manifest.json')['plan'],sort_keys=True,separators=(',',':'),
                      allow_nan=False).encode()
    if manifest['source']!=sha256(plan).hexdigest() or manifest['split']!='development':
        raise ValueError('unexpected source')
    n = reconcile(rows(source/'conditions.csv'),rows(folder/'summary.csv'))
    if n!=25600 or n!=manifest['windows']:
        raise ValueError('incomplete screen')
    return n


if __name__=='__main__':
    print('Verified original decision windows',verify())
