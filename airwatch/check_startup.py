"""Rebuild the control rates and paired totals from the published circuit table."""
from collections import defaultdict
from itertools import product

from .check_archive import METRICS,read,rows,verify_files

CONDITIONS = ('matched','larger_noise','short_memory','switch','clock','rough_bearing',
              'interrupted','interrupted_noisy','combined')
POLICIES = ('nominal','roughness','minimum','immediate','staged','guarded','cautious')
STAGES = ('cold','roughness','ready')
FIELDS = ('seconds','packets','opportunities','measured','active','episodes','clusters',
          *STAGES,*(s+'_starts' for s in STAGES))


def reconcile(data,summary,periods,repeats):
    expected = set(product(periods,range(repeats),CONDITIONS,POLICIES))
    index = {}
    panels = defaultdict(list)
    for r in data:
        key = actor,seed,c,m = r['actor'],int(r['seed']),r['condition'],r['policy']
        if key not in expected:
            raise ValueError('duplicate or unknown circuit')
        expected.remove(key)
        a = {k:int(r[k]) for k in (*FIELDS,'nominal','strict')}
        n = periods[actor]*5
        interrupted = c in ('interrupted','interrupted_noisy','combined')
        if (min(a.values())<0 or a['packets']!=n or a['seconds']*5!=n
                or a['opportunities']!=(n*9//10 if interrupted else n-5)
                or not a['clusters']<=a['episodes']<=a['active']<=a['measured']<=a['opportunities']
                or bool(a['active'])!=bool(a['clusters'])
                or sum(a[s] for s in STAGES)!=a['measured']
                or sum(a[s+'_starts'] for s in STAGES)!=a['episodes']
                or any(a[s+'_starts']>a[s] for s in STAGES)):
            raise ValueError('inconsistent circuit exposure')
        index[key] = a
        for scope in ('all',actor):
            panels[scope,c,m].append(a)
    if expected:
        raise ValueError('missing circuit')
    for (actor,seed,c,m),a in index.items():
        ref = index[actor,seed,c,'nominal']
        strict = index[actor,seed,c,'minimum']
        if (a['nominal']!=ref['episodes'] or a['strict']!=strict['episodes']
                or a['active']>ref['active'] or ref['measured']!=a['opportunities']
                or any(a[s]!=(0 if m=='minimum' and s!='ready' or m=='roughness' and s=='cold'
                              else ref[s]) for s in STAGES)):
            raise ValueError('mismatched exposure or control')
        if m in POLICIES[4:] and a['active']>index[actor,seed,c,POLICIES[POLICIES.index(m)-1]]['active']:
            raise ValueError('nested threshold mismatch')
    for r in summary:
        group = panels.pop((r['scope'],r['condition'],r['policy']),None)
        if not group:
            raise ValueError('unexpected summary')
        total = {k:sum(a[k] for a in group) for k in FIELDS}
        for k in ('nominal','strict'):
            diff = [a['episodes']-a[k] for a in group]
            total[k+'_fewer'] = sum(x<0 for x in diff)
            total[k+'_more'] = sum(x>0 for x in diff)
            total[k+'_delta'] = sum(diff)
        total.update(runs=len(group),any_response=sum(bool(a['episodes']) for a in group))
        if any(int(r[k])!=v for k,v in total.items()):
            raise ValueError('summary differs from paired control receipts')
        for k in ('episodes','clusters'):
            if not abs(float(r[k+'_per_hour'])-total[k]*3600/total['seconds'])<=5.001e-7:
                raise ValueError('wrong wall-clock rate')
        for k,den in [('measured','packets'),('active','measured')]:
            if not abs(float(r[k+'_fraction'])-total[k]/total[den])<=5.001e-8:
                raise ValueError('wrong exposure fraction')
    if panels:
        raise ValueError('summary incomplete')
    return len(index)


def verify(root=METRICS):
    folder = root/'startup_853'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    if (p['experiment']!='startup853' or p['split']!='development' or p['hz']!=5 or p['repeats']!=20
            or p['fps']!=30 or p['bound']!=.25 or p['multiplier']!=4. or tuple(p['policies'])!=POLICIES
            or tuple(p['conditions'])!=CONDITIONS or sorted(p['periods'].values())!=[600,600,600,960,960]):
        raise ValueError('unexpected optical controls')
    n = reconcile(rows(folder/'circuits.csv'),rows(folder/'summary.csv'),p['periods'],p['repeats'])
    if n!=6300 or n!=manifest['runs']:
        raise ValueError('incomplete optical control study')
    return n


if __name__=='__main__':
    print('Verified full-circuit optical control runs',verify())
