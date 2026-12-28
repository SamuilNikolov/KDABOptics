"""Check stored treatment coverage, decision partitions and frozen baselines."""
import csv
from itertools import product
from pathlib import Path


def read(path):
    with path.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def check(folder):
    base=read(folder/'timing_hints.csv')
    extra=read(folder/'timing_guard.csv')
    rows=base+extra
    methods=('point','unknown','overlap','hint','hint_overlap','wide','guard')
    cases=('fresh','fixed','jitter','burst','ramp','half','outlier','under','over',
           'reset','fixed_reset','partial_reset','stuck')
    six=set(product(('trainer','roll42','crossing'),('three-decks','sunset')))
    earlier=set(product(('climb','departure','elevated','twin42','twin62','jet739'),
                         ('high-noon','cold-front','backlight')))
    earlier.update([('arrival','cold-front'),('arrival','high-noon'),
                    ('raised','backlight'),('raised','cold-front'),('raised','high-noon')])
    keys={(r['shot'],r['sky'],r['case'],r['method']):r for r in rows}
    expected={(a,b,c,d) for a,b in six|earlier for c in cases for d in methods}
    if len(keys)!=len(rows) or set(keys)!=expected or len(base)!=29*60:
        raise ValueError('incomplete treatment design')
    for (shot,sky,case,method),r in keys.items():
        if r['cohort']!=('six' if (shot,sky) in six else 'earlier') or r['take']!='1':
            raise ValueError('wrong clip group')
        f={k:int(v) for k,v in r.items() if k not in
           ('cohort','shot','sky','take','case','method','width_sum_m')}
        n=f['eligible']
        def total(*names):
            return sum(f[k] for k in names)
        if (min(f.values())<0 or f['trials']!=256 or not f['suspect']<=n<=256 or
                total('clear','alerts','unresolved','conflict')!=n or
                total('positive','negative','wrong_sign','suspect_hits','shifted_clear',
                      'shifted_unresolved')!=2*(n-f['conflict']) or
                max(f['positive'],f['negative'],f['covers'],f['midpoint_near'])>n-f['suspect'] or
                f['precise']>f['midpoint_near'] or not 0.<=float(r['width_sum_m'])<1.e7):
            raise ValueError('inconsistent decision or accuracy counts')
        ref=keys[shot,sky,'fresh','point']
        if any(r[k]!=ref[k] for k in ('eligible','suspect')):
            raise ValueError('timing changed optical support')
        if method in ('point','unknown','overlap') and case not in ('fresh','fixed','burst','ramp'):
            same=keys[shot,sky,'fixed' if case=='fixed_reset' else 'jitter',method]
            if any(r[k]!=same[k] for k in r if k!='case'):
                raise ValueError('a blind method used metadata')
        if method=='guard' and case in ('fresh','reset','fixed_reset'):
            same=keys[shot,sky,case,'unknown']
            if any(r[k]!=same[k] for k in r if k!='method'):
                raise ValueError('zero guard did not revert to full range')
    seen=0
    for old in read(folder/'acquisition_age.csv'):
        if old['mode'] not in ('point','unknown'):
            continue
        r=keys[old['shot'],old['sky'],'fixed' if int(old['aged']) else 'fresh',old['mode']]
        for before,after in (('scored','eligible'),('suspect','suspect'),('alerts','alerts'),
                              ('ahead_hits','positive'),('behind_hits','negative'),
                              ('all_within_10m','precise'),('resolved_clear','clear')):
            if old[before]!=r[after]:
                raise ValueError('frozen comparison changed')
        seen+=1
    if seen!=24:
        raise ValueError('missing frozen comparison')
    return len(rows)


if __name__=='__main__':
    print(check(Path(__file__).resolve().parents[1]/'docs/metrics'),'treatments verified')
