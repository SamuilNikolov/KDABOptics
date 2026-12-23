"""Audit identical phase populations and common control comparisons without rerunning a detector."""
from hashlib import sha256
import json

from .check_archive import METRICS,read,rows,verify_files
from .check_phase import verify as verify_phase

METHODS = ('nominal','roughness','residual','minimum')


def check_pair(r,other,prefix):
    common,gain,loss,both = [int(r[prefix+'_'+k]) for k in ('common','gained','lost','both')]
    n,a,b = int(r['windows']),int(r['quiet']),int(other['quiet'])
    if (not max(0,a+b-n,int(r['all_quiet']))<=common<=min(a,b)
            or min(gain,loss,both)<0 or both+gain+loss>common
            or int(r[prefix+'_extra_s_n'])!=both):
        raise ValueError('wrong shared population or latency counts')
    for panel,hits,size in [(r,both+gain,a),(other,both+loss,b)]:
        if not hits<=int(panel['paired'])<=hits+size-common:
            raise ValueError('impossible comparison on common controls')


def reconcile(source,data):
    def triple(r):
        return int(r['hz']),r['condition'],r['case']
    ref = {triple(r):r for r in source}
    index = {(*triple(r),r['method']):r for r in data}
    if len(index)!=len(data) or set(index)!={(*k,m) for k in ref for m in METHODS}:
        raise ValueError('wrong scale arms')
    total = 0
    for (h,c,k,m),r in index.items():
        n,quiet,shared,alerts,early = [int(r[f]) for f in ('windows','quiet','all_quiet','alerts','early')]
        total += n
        old = ref[h,c,k]
        control = index[h,c,'noisy',m]
        if (n!=int(old['windows']) or n!=int(r['scale_n']) or not 0<=int(r['calibrated'])<=n
                or not 0<=shared<=quiet<=n or not 0<=alerts<=n or not 0<=early<=n
                or not 1<=float(r['scale_p50'])<=float(r['scale_p95'])<=4
                or any(r[f]!=control[f] for f in ('early','quiet','all_quiet','scale_p50','scale_p95','calibrated'))
                or shared!=int(index[h,c,k,'nominal']['all_quiet'])):
            raise ValueError('different scale exposure or prehistory')
        original = {'nominal':'optical','roughness':'scaled'}.get(m)
        if original:
            for field in (('alerts','early') if k=='noisy' else ('alerts','early','quiet','paired','delay_s_n')):
                if int(r[field])!=int(old[original+'_'+field]):
                    raise ValueError('original phase response did not reproduce')
        if k=='noisy':
            if not max(early,alerts)<=n-quiet<=early+alerts:
                raise ValueError('control counts do not reconcile')
            continue
        paired = int(r['paired'])
        if (not 0<=int(r['within_2s'])<=int(r['within_5s'])<=paired<=min(quiet,alerts)
                or not max(0,paired+shared-quiet)<=int(r['shared_hits'])<=min(paired,shared)
                or paired!=int(r['delay_s_n'])):
            raise ValueError('inconsistent paired detections')
        for label,method in [('original','nominal'),('roughness','roughness')]:
            check_pair(r,index[h,c,k,method],label)
    return total


def verify(root=METRICS):
    verify_phase(root)
    folder = root/'scale_844'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    source = root/'phase_840'
    encoded = json.dumps(read(source/'manifest.json')['plan'],sort_keys=True,separators=(',',':'),
                         allow_nan=False).encode()
    if (plan['source']!=sha256(encoded).hexdigest() or plan['experiment']!='scale844'
            or plan['split']!='development' or tuple(plan['methods'])!=METHODS):
        raise ValueError('unexpected comparison study')
    n = reconcile(rows(source/'conditions.csv'),rows(folder/'summary.csv'))
    if n!=128000 or n!=manifest['windows']:
        raise ValueError('wrong scale comparison size')
    return n


if __name__=='__main__':
    print('Verified optical scale windows',verify())
