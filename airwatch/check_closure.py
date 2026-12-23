"""Reconcile report-only and optical evidence against the earlier camera archive."""
from itertools import product
from math import isfinite

from . import check_chord
from .check_archive import METRICS,read,rows,verify_files
from .check_delivery import partitions,check_panels
from .check_sight import identifier

INTEGRATED = ('side5','climb5','speed10','radial10')
ARMS = (*product(check_chord.POSITIONS,check_chord.CASES),('delay','lag200'),('radial150','turning150'),
        *((k,'nominal') for k in INTEGRATED),*((k,k) for k in INTEGRATED))
METHODS = ('endpoints','linear','correlated')
SCALES = ('ray','span')
LIMITS = {'20':4.,'35':2.5}
OPTICAL = ('absent','unknown','wrong','verified','raw','flag','control','paired','detected_accurate')
FEED = ('internal','internal_vs_base','internal_vs_position','internal_accurate')
COUNTS = ('windows',*OPTICAL,*FEED,'optical_only','internal_only','both','neither','unverified_internal')
MEASURES = ('expected','amount','error','optical_target','optical_amount','optical_error')


def check(r,n):
    x = {k:int(r[k]) for k in COUNTS}
    v,a,b = x['verified'],x['flag'],x['internal']
    if (x['windows']!=n or min(x.values())<0 or max(x.values())>n
            or sum(x[k] for k in ('absent','unknown','wrong','verified'))!=n
            or not a<=x['raw']<=a+x['unknown']+x['wrong']
            or not x['detected_accurate']<=x['paired']<=min(x['control'],a)
            or not a+x['control']-x['paired']<=v
            or max(x[k] for k in FEED)>b or x['unverified_internal']>n-v
            or a!=x['optical_only']+x['both']
            or b!=x['internal_only']+x['both']+x['unverified_internal']
            or v!=a+x['internal_only']+x['neither']
            or r['case']=='nominal' and (a+x['control']!=v or x['paired'] or x['internal_vs_position'])):
        raise ValueError('inconsistent report and image counts')
    for k in MEASURES:
        required = v if k in ('optical_amount','optical_error') else n
        lo,hi = r[k+'_p50'],r[k+'_p95']
        if (int(r[k+'_n'])!=required or not required and (lo or hi)
                or required and not (0.<=float(lo)<=float(hi) and isfinite(float(hi)))):
            raise ValueError('invalid discrepancy quantile')
    return x


def reconcile(data,clips,previous):
    parts = partitions(clips)
    size = {s:i*12 for part in parts for s,i in part.items()}
    size['all'] = 288
    expected = {(s,p,c,n,m,k) for s,(p,c),n,m,k in product(size,ARMS,LIMITS,METHODS,SCALES)
                if s=='all' or n=='20' and m=='endpoints'}
    index = {}
    for r in data:
        key = tuple(r[k] for k in ('scope','position','case','intervals','method','scale'))
        if key not in expected:
            raise ValueError('unexpected combined comparison')
        expected.remove(key)
        index[key] = check(r,size[key[0]])
    if expected:
        raise ValueError('incomplete motion panel')
    check_panels({key:v for key,v in index.items() if key[3:5]==('20','endpoints')},parts,COUNTS)
    for (s,p,c,n,m,k),x in index.items():
        base = index[s,'noisy','nominal',n,m,k]['internal']
        ctrl = index[s,p,'nominal',n,m,k]
        for b,paired in [(base,'internal_vs_base'),(ctrl['internal'],'internal_vs_position')]:
            if not max(0,x['internal']-b)<=x[paired]<=min(x['internal'],size[s]-b):
                raise ValueError('incompatible control counts')
        if (any(x[f]!=index[s,p,c,'20','endpoints',k][f] for f in OPTICAL)
                or any(x[f]!=index[s,p,c,n,m,'ray'][f] for f in FEED)
                or any(x[f]!=ctrl[f] for f in ('absent','unknown','wrong','verified','control'))):
            raise ValueError('different marginal results')
    keys = set()
    for r in previous:
        if int(r['intervals'])!=20 or r['method'] not in SCALES:
            continue
        key = r['scope'],r['position'],r['case'],'20','endpoints',r['method']
        if key in keys or any(index[key][k]!=int(r[k]) for k in OPTICAL):
            raise ValueError('unmatched Chord880 comparison')
        keys.add(key)
    if len(keys)!=len(size)*96:
        raise ValueError('incomplete earlier panel')
    return sum(x['windows'] for key,x in index.items() if key[0]=='all')


def audit(folder):
    check_chord.verify()
    earlier = METRICS/'chord_880'
    prior = read(earlier/'manifest.json')
    verify_files(folder)
    meta = read(folder/'manifest.json')
    p = meta['plan']
    if (p['experiment']!='closure909' or p['split']!='development' or p['prior']!=identifier(prior['plan'])
            or p['clips']!=prior['plan']['clips'] or meta['jobs']!=288 or meta['reference']!=prior['rows']
            or p['index']!=73 or p['hz']!=5 or p['threshold']!=2. or p['limits']!=LIMITS
            or p['arms']!=list(map(list,ARMS)) or tuple(p['methods'])!=METHODS or tuple(p['scales'])!=SCALES):
        raise ValueError('unexpected paired design')
    return reconcile(rows(folder/'summary.csv'),p['clips'],rows(earlier/'summary.csv'))


if __name__=='__main__':
    print('Verified',audit(METRICS/'closure_909'))
