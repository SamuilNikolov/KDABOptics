"""Check the sparse replay inventory, nested budgets and strict study overlap offline."""
from hashlib import sha256
import json

from .check_archive import METRICS,read,rows,verify_files
from .check_steps import verify as check_reference


def verify(root=METRICS):
    check_reference(root)
    folder,source = root/'gaps_838',root/'steps_837'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    encoded = json.dumps(read(source/'manifest.json')['plan'],sort_keys=True,
                         separators=(',',':'),allow_nan=False).encode()
    if plan['source']!=sha256(encoded).hexdigest() or plan['repeats']!=12:
        raise ValueError('wrong source study')
    refs = {(r['scope'],r['hz'],r['order']):r for r in rows(source/'decisions.csv')
            if r['case']=='loss_side25' and r['scope'] not in ('positive','negative')}
    # Independent timestamp-only ceilings from airwatch.step_availability.
    counts = {'1':[58,234],'2':[61,240,282],'5':[58,223,273],'10':[3,175,260]}
    budgets = {h:['1.5','2.25','3.25'][:len(v)] for h,v in counts.items()}
    cases = ('noisy','delay','side25','up10','radial150')
    index = {}
    for r in rows(folder/'summary.csv'):
        key = r['scope'],r['hz'],r['order'],r['budget'],r['case']
        if key in index:
            raise ValueError('duplicate gap arm')
        index[key] = r
    expected = {(s,h,m,b,c) for s,h,m in refs for b in budgets[h] for c in cases}
    if set(index)!=expected:
        raise ValueError('missing study arms')
    total = 0
    for (s,h,m,b,c),r in index.items():
        ref = refs[s,h,m]
        base = index[s,h,m,'1.5',c]
        if s=='all':
            total += int(r['windows'])
            if int(r['eligible'])!=counts[h][budgets[h].index(b)]:
                raise ValueError('opportunity count differs from schedule')
        if (r['windows']!=ref['windows'] or int(r['alarm'])-int(base['alarm'])!=int(r['new_alarms'])
                or not 0<=int(r['alarm'])<=int(r['raw'])<=int(r['windows'])):
            raise ValueError('alarm counts differ')
        if c=='side25' and b=='1.5':
            for a,z in [('eligible','eligible'),('baseline','baseline'),('alarm','guarded'),
                        ('aligned','guarded_aligned'),('raw','peak')]:
                if r[a]!=ref[z]:
                    raise ValueError('strict replay differs from preceding study')
        if c=='noisy':
            if r['aligned'] or r['verified']:
                raise ValueError('spurious alignment credit on a control')
            continue
        for key,prefix in [('aligned',''),('verified','verified_')]:
            if int(r[key])-int(base[key])!=int(r[prefix+'gained'])-int(r[prefix+'lost']):
                raise ValueError('unreconciled matched change')
        if (not 0<=int(r['verified'])<=int(r['aligned'])<=min(int(r['alarm']),int(r['eligible']))
                or r['aligned']!=r['vector_error_m_n'] or r['verified']!=r['verified_plane_m_n']):
            raise ValueError('unreconciled localization denominators')
    if total!=31680 or manifest['windows']!=total:
        raise ValueError('incomplete sparse trial')
    return total


if __name__=='__main__':
    print('Verified sparse fits',verify())
