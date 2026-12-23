"""Offline reconciliation of simulated circuit control hours, tests and alert rates."""
from .check_archive import METRICS,read,rows,verify_files

ACTORS = dict(A320neo=960,B739=960,DA42=600,DA62=600,C172P=600)
CONTROLS = ['matched','missing','clock_step','time_jitter','short_memory','larger_noise','invalid_fix']
RATES = [1,2,5,10]
PHASES = ('lineup','rotation','liftoff','crosswind','downwind','base','final','flare',
          'touchdown','slow','exit')
ALERTS = ('raw','alarms','adjusted')
COUNTS = ('circuits','seconds','valid','invalid','tested','calibrated','cold_alarms','removed',
          *ALERTS,*(k+'_circuits' for k in ALERTS),*('guarded_'+p for p in PHASES))


def reconcile(records,repeats):
    remaining = {(s,h,m,g,c) for s in ['all',*ACTORS] for h in RATES for m in (1,2)
                 for g in ([1.5,2.25] if h==1 else [1.5,2.25,3.25]) for c in CONTROLS}
    index = {}
    for r in records:
        s,h,m,g,c = r['scope'],int(r['hz']),int(r['order']),float(r['budget']),r['condition']
        key = s,h,m,g,c
        if key not in remaining:
            raise ValueError('extra or duplicate circuit arm')
        remaining.remove(key)
        a = {k:int(r[k]) for k in COUNTS}
        index[key] = a
        seconds = repeats*(sum(ACTORS.values()) if s=='all' else ACTORS[s])
        ticks = h*seconds
        if (min(a.values())<0 or int(r['seeds'])!=repeats or a['seconds']!=seconds
                or a['circuits']!=repeats*(5 if s=='all' else 1) or float(r['hours'])!=round(seconds/3600,6)
                or a['invalid']!=(ticks//15 if c=='invalid_fix' else 0)
                or a['valid']+a['invalid']>ticks or (c!='missing' and a['valid']+a['invalid']!=ticks)):
            raise ValueError('incorrect exposure')
        if (not a['cold_alarms']<=a['adjusted']<=a['alarms']<=a['raw']<=a['tested']<=a['valid']
                or a['adjusted']+a['removed']!=a['alarms']
                or a['alarms']-a['cold_alarms']>a['calibrated']
                or a['cold_alarms']+a['calibrated']>a['tested']
                or sum(a['guarded_'+p] for p in PHASES)!=a['alarms']):
            raise ValueError('inconsistent alarm or phase counts')
        for k in ALERTS:
            rate = round(3600*a[k]/seconds,6)
            if (float(r[k+'_per_hour'])!=rate or bool(a[k+'_circuits'])!=bool(a[k])
                    or a[k+'_circuits']>min(a[k],a['circuits'])
                    or k!='raw' and not float(r[k+'_seed_min'])<=rate<=float(r[k+'_seed_max'])):
                raise ValueError('incorrect normalized rate or affected circuits')
    if remaining:
        raise ValueError('missing control arms')
    total = 0
    for (s,h,m,g,c),r in index.items():
        if s=='all':
            total += r['circuits']
            if any(sum(index[x,h,m,g,c][k] for x in ACTORS)!=r[k] for k in COUNTS):
                raise ValueError('unreconciled aircraft totals')
        if g!=1.5:
            prev = index[s,h,m,1.5 if g==2.25 else 2.25,c]
            if (any(prev[k]!=r[k] for k in ('valid','invalid'))
                    or any(prev[k]>r[k] for k in COUNTS)):
                raise ValueError('nested gap budgets lost opportunities')
    return total


def verify(root=METRICS):
    folder = root/'circuits_839'
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    p = manifest['plan']
    if (p['experiment']!='circuits839' or p['conditions']!=CONTROLS or p['rates']!=RATES
            or p['orders']!=[1,2] or p['warmup']!=12 or p['repeats']!=10
            or {k:v['period'] for k,v in p['tracks'].items()}!=ACTORS):
        raise ValueError('unexpected control design')
    total = reconcile(rows(folder/'summary.csv'),p['repeats'])
    if total!=7700 or manifest['detector_rows']!=total:
        raise ValueError('incomplete control inventory')
    return total


if __name__=='__main__':
    print('Verified detector circuits',verify())
