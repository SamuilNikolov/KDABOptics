"""Audit conditional height tables and verify matched prompt delivery against Elevation857."""
from hashlib import sha256
from itertools import product
import json

from .check_archive import METRICS, read, rows, verify_files
from .check_delivery import partitions, check_panels
from .check_elevation import counts, FIELDS

CASES = ('noisy','up10','drift2','up_drift','delay','up_delay','ground150','up_reverse150')
MATCH = dict(zip(CASES[1::2], CASES[::2]))
PROFILES = (('prompt',250), ('bursty',250), ('slow',250), ('slow',800))
EXTRA = ('absent','warming','releases','recovered','timely','timely_paired')


def verify(root=METRICS):
    folder = root/'intermittent_862'
    for d in (folder,root/'delivery_841',root/'elevation_857'):
        verify_files(d)
    m = read(folder/'manifest.json')
    plan = m['plan']
    prior = dict(read(root/'delivery_841'/'manifest.json')['plan'], repeats=12)
    expected = sha256(json.dumps(prior,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=expected or plan['clips']!=prior['clips'] or len(plan['clips'])!=24
            or tuple(plan['cases'])!=CASES or plan['gaps']!=[0,1,2] or plan['endpoint']!=73
            or plan['experiment']!='intermittent862' or plan['split']!='development'):
        raise ValueError('unexpected design')
    ref = {(r['case'],float(r['cap_m'])):r for r in rows(root/'elevation_857'/'summary.csv')
           if r['scope']=='all' and float(r['duration'])==6.}
    groups = partitions(plan['clips'])
    sizes = {k:v*12 for group in groups for k,v in group.items()}
    sizes['all'] = 288
    keys = set(product(sizes,PROFILES,CASES,range(3),(50.,200.)))
    index = {}
    n = 0
    for r in rows(folder/'summary.csv'):
        key = s,ph,c,g,b = (r['scope'],(r['profile'],int(r['hold_ms'])),r['case'],
                          int(r['gaps']),float(r['cap_m']))
        if key not in keys:
            raise ValueError('unexpected cell')
        keys.remove(key)
        a = counts(r,sizes[s],MATCH)
        a.update({k:int(r[k]) for k in EXTRA})
        v = a['valid']
        if (min(a.values())<0 or a['releases']>80*sizes[s]
                or a['absent']+a['warming']>a['unavailable']
                or not a['timely_paired']<=min(a['timely'],a['paired'])<=v
                or a['timely']>v or ph[1]==800 and a['timely']
                or a['recovered']>v or not g and a['recovered']
                or int(r['decision_s_n'])!=v
                or v and not 15.6<=float(r['decision_s_p50'])<=float(r['decision_s_p95'])<=16.8):
            raise ValueError('inconsistent availability')
        if s=='all':
            if b==50:
                n += a['windows']
            if ph==PROFILES[0] and any(a[k]!=int(ref[c,b][k]) for k in FIELDS):
                raise ValueError('prompt reference mismatch')
        index[key] = a
    if keys or n!=m['windows'] or n!=27648:
        raise ValueError('incomplete study')
    check_panels(index,groups,FIELDS+EXTRA)
    for (s,ph,c,g,b),a in index.items():
        if c in MATCH:
            other = index[s,ph,MATCH[c],g,b]
            if a['quiet']!=other['valid']-other['confirmed']:
                raise ValueError('unmatched quiet control')
        strict = index[s,ph,c,0,b]
        if (a['valid']!=strict['valid']+a['recovered']
                or any(a[k]!=index[s,ph,'noisy',0,50.][k] for k in ('releases','absent'))):
            raise ValueError('changed trials')
        if g:
            prev = index[s,ph,c,g-1,b]
            if any(a[k]<prev[k] for k in (*FIELDS,'timely','timely_paired') if k!='unavailable'):
                raise ValueError('lost existing evidence')
        if b==200:
            small = index[s,ph,c,g,50.]
            if (any(a[k]!=small[k] for k in ('valid','timely','recovered'))
                    or any(a[k]>small[k] for k in ('confirmed','raw','signed'))
                    or a['covered']<small['covered']):
                raise ValueError('inconsistent allowances')
    return n


if __name__=='__main__':
    print('Verified intermittent windows',verify())
