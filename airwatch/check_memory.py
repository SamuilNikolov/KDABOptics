"""Independently reconcile the two-lag study with archived circuit and dose results."""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json

from . import check_dose, check_rapid
from .check_archive import METRICS,read,rows,verify_files

FILES = dict(controls=('memory_870','rapid_858'),direction=('memory_871','dose_866'))
METHODS = ('nominal','fast','peak','direct','moderate','cautious','screened','strict')
CHAINS = [('nominal','direct','moderate','cautious','peak'),('nominal','screened','strict','peak')]
EXTRA = ('calibrated','relaxed','added')


def circuits(folder,prior):
    ref = {(r['actor'],r['seed'],r['condition'],r['policy']):r for r in rows(prior/'circuits.csv')}
    keys = {(*k[:3],m) for k in ref for m in METHODS}
    index = {}
    groups = defaultdict(list)
    for r in rows(folder/'circuits.csv'):
        key = actor,seed,c,m = (r['actor'],r['seed'],r['condition'],r['policy'])
        if key not in keys:
            raise ValueError('unexpected circuit')
        keys.remove(key)
        new = m in METHODS[3:]
        fields = check_rapid.FIELDS+(EXTRA if new else ())
        a = {k:int(r[k]) for k in fields}
        index[key] = a
        b = ref[actor,seed,c,'peak' if new else m]
        if (any(r[k]!=b[k] for k in (check_rapid.FIELDS[:3] if new else check_rapid.FIELDS))
                or not 0<=a['clusters']<=a['episodes']<=a['active']<=a['measured']
                or bool(a['clusters'])!=bool(a['active'])
                or new and not 0<=a['relaxed']<=a['calibrated']<=a['measured']
                or new and not 0<=a['active']-int(b['active'])==a['added']<=2*a['relaxed']
                or not new and any(r[k] for k in EXTRA)):
            raise ValueError('invalid full-circuit counts')
        for scope in ('all',actor):
            groups[scope,c,m].append(a)
    if keys:
        raise ValueError('incomplete controls')
    for actor,seed,c,m in index:
        if m!='peak':
            continue
        for chain in CHAINS:
            values = [index[actor,seed,c,k] for k in chain]
            for label,items in [('active',values),('relaxed',values[1:-1])]:
                if any(a[label]<b[label] for a,b in zip(items,items[1:])):
                    raise ValueError('non-nested control activity')
    for row in rows(folder/'summary.csv'):
        key = row['scope'],row['condition'],row['policy']
        if key not in groups:
            raise ValueError('unknown control panel')
        g = groups.pop(key)
        total = {k:sum(r[k] for r in g) for k in g[0]}
        if (any(int(row[k])!=n for k,n in total.items()) or int(row['runs'])!=len(g)
                or int(row['any_response'])!=sum(r['episodes']>0 for r in g)
                or any(float(row[k+'_per_hour'])!=round(total[k]/(total['packets']/18000.),6)
                       for k in ('episodes','clusters'))
                or float(row['measured_fraction'])!=round(total['measured']/total['packets'],7)
                or float(row['active_fraction'])!=round(total['active']/total['measured'],7)):
            raise ValueError('incorrect control rates')
    if groups:
        raise ValueError('missing full circuit panels')
    return len(index)


def gain(a,base,gained,lost):
    hits,peak = a['signed'],base['signed']
    if (not 0<=gained<=min(hits,a['windows']-peak)
            or not 0<=lost<=min(peak,a['windows']-hits) or hits-peak!=gained-lost):
        raise ValueError('incorrect matched gains')


def directions(folder,prior):
    def key(r):
        return (r['condition'],int(r['delay_ms']),r['method'],r['direction'],int(r['metres']))
    original = {key(r):r for r in rows(prior/'summary.csv') if r['scope']=='all'}
    arms = list(product(check_dose.CONDITIONS,(0,200),METHODS))
    grid = [('control',0),*product(check_dose.DIRS,check_dose.SIZES)]
    expected = {(*arm,*dose) for arm,dose in product(arms,grid)}
    index = {}
    quiet = {}
    for r in rows(folder/'summary.csv'):
        k = c,h,m,d,n = key(r)
        if k not in expected or r['scope']!='all':
            raise ValueError('inconsistent dose set')
        expected.remove(k)
        base = original[c,h,'peak',d,n]
        if m in METHODS[:3] and any(r[label]!=value for label,value in original[k].items()):
            raise ValueError('different baseline')
        a = check_dose.counts(r,n,320)
        if quiet.setdefault(k[:3],a['quiet'])!=a['quiet']:
            raise ValueError('changed quiet controls')
        gain(a,{'signed':int(base['signed'])},int(r['gained']),int(r['lost']))
        if m=='peak' and (int(r['gained']) or int(r['lost'])):
            raise ValueError('peak disagrees with itself')
        index[k] = a
    if expected:
        raise ValueError('incomplete shifts')
    for c,h in product(check_dose.CONDITIONS,(0,200)):
        for d,n in grid:
            for chain in CHAINS:
                series = [index[c,h,m,d,n] for m in chain]
                for a,b in zip(series,series[1:]):
                    if a['quiet']>b['quiet'] or a['raw']<b['raw'] or a['covered']>b['covered']:
                        raise ValueError('non-nested dose counts')
    expected = set(product(arms,check_dose.DIRS))
    for r in rows(folder/'levels.csv'):
        arm = r['condition'],int(r['delay_ms']),r['method']
        d = r['direction']
        if ((arm,d) not in expected or int(r['windows'])!=320
                or r['scope']!='all' or int(r['quiet'])!=quiet[arm]):
            raise ValueError('invalid response summary')
        expected.remove((arm,d))
        for label,field in [('at_2s','by_2s'),('at_5s','by_5s'),('at_9s','signed')]:
            series = [index[(*arm,d,v)][field] for v in check_dose.SIZES]
            j = max((j for j,x in enumerate(series) if x<288),default=-1)+1
            if r[label]!=('' if j==len(series) else str(check_dose.SIZES[j])):
                raise ValueError('incorrect response level')
    if expected:
        raise ValueError('missing response summary')
    return len(index)*320-len(original)*320


def verify(source,root=METRICS):
    name,old = FILES[source]
    folder = root/name
    prior = root/old
    if source=='controls':
        check_rapid.verify('controls',root)
    else:
        check_dose.verify(root)
    verify_files(folder)
    obj = read(folder/'manifest.json')
    plan = obj['plan']
    previous = read(prior/'manifest.json')['plan']
    tag = sha256(json.dumps(previous,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if (plan['prior']!=tag or plan['tasks']!=previous['tasks'] or plan['split']!='development'
            or plan['experiment']!=name.replace('_','') or tuple(plan['methods'])!=METHODS
            or plan['margins']!={'direct':0.,'moderate':.1,'cautious':.2}
            or plan['gates']!={'screened':2.25,'strict':2.5}
            or (plan['lag'],plan['history'],plan['delay'])!=(5,50,10)):
        raise ValueError('different policy definition')
    n = (circuits if source=='controls' else directions)(folder,prior)
    if n!=obj['comparisons'] or n!=(7200 if source=='controls' else 3136000):
        raise ValueError('incorrect total')
    return n


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=FILES)
    print('Verified memory comparisons',verify(p.parse_args().source))
