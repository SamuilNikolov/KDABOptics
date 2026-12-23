"""Check the archived elevation study with only the standard library."""
import argparse
from hashlib import sha256
from itertools import product
import json
import math

from . import check_height as analytical, check_recorded_height as recorded
from .check_archive import METRICS, read, rows, verify_files
from .check_delivery import partitions

CAPS = (0.,25.,50.,100.,200.,500.)
EXTRA = ('ground150','ground500','up_ground150','up_reverse150')
FIELDS = ('windows','valid','raw','confirmed','signed','quiet','common','paired',
          'paired_within_2m','covered','unknown','wrong','unavailable','outside')


def counts(row, size, controls):
    a = {k:int(row[k]) for k in FIELDS}
    c, v = row['case'], a['valid']
    scored = 0 if c=='radial150' else v
    if (a['windows']!=size or any(x<0 or x>size for x in a.values())
            or v+sum(a[k] for k in ('unknown','wrong','unavailable','outside'))!=size
            or not 0<=a['raw']-a['confirmed']<=a['unknown']+a['wrong']
            or not a['paired_within_2m']<=a['paired']<=a['signed']<=a['confirmed']<=v
            or not max(a['paired'], v+a['quiet']-size)<=a['common']<=min(v,a['quiet'])
            or a['paired']<a['common']+a['signed']-v or a['covered']>scored
            or c not in controls and a['quiet']
            or c not in controls and c!='along10' and a['signed']
            or c not in controls and c not in ('along10','radial150') and a['confirmed']+a['covered']!=v):
        raise ValueError('inconsistent elevation outcomes')
    for key,n in [('error_m',scored),('width_m',v),('critical_m',int(row['critical_m_n']))]:
        lo,hi = row[key+'_p50'],row[key+'_p95']
        if (not 0<=n<=v or n!=int(row[key+'_n']) or not n and (lo or hi)
                or n and not 0<=float(lo)<=float(hi)<math.inf):
            raise ValueError('unexpected elevation quantiles')
    return a


def verify(source, root=METRICS):
    if source not in ('analytical','recorded'):
        raise ValueError('unknown study')
    visual = source=='recorded'
    module = recorded if visual else analytical
    module.verify(root)
    experiment = 'elevation857' if visual else 'elevation856'
    folder = root/('elevation_857' if visual else 'elevation_856')
    baseline = root/('recorded_height_852' if visual else 'height_851')
    verify_files(folder)
    manifest = read(folder/'manifest.json')
    plan = manifest['plan']
    base = read(baseline/'manifest.json')['plan']
    prior = sha256(json.dumps(base,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    parts = partitions(base['clips']) if visual else [{k:40 for k in
             read(root/'clock_845'/'manifest.json')['plan']['phases']}]
    sizes = {k:v*(12 if visual else 1) for group in parts for k,v in group.items()}
    cases = module.CASES+EXTRA
    controls = dict(module.CONTROL,up_ground150='ground150',up_reverse150='ground150')
    sigmas = [3.] if visual else [.5,3.,6.]
    durations = [4.,6.] if visual else [6,14,30]
    if (plan['baseline']!=prior or plan['controls']!=controls or tuple(plan['cases'])!=cases
            or plan['source']!=source or plan['experiment']!=experiment or plan['split']!='development'
            or plan['sigmas']!=sigmas or plan['durations']!=durations or tuple(plan['caps'])!=CAPS
            or plan['design_m']!=50. or plan['bound_s']!=.25):
        raise ValueError('unrecognized elevation plan')
    ref = {(r['scope'],r['case'],float(r['duration'])):r for r in rows(baseline/'summary.csv')
           if r['arm']=='constant'} if visual else {}
    expected = set(product(['all'],cases,sigmas,durations,CAPS))
    expected.update(product(sizes,cases,[3.],durations,[50.]))
    index = {}
    for r in rows(folder/'summary.csv'):
        key = scope,c,s,d,b = r['scope'],r['case'],float(r['sigma']),float(r['duration']),float(r['cap_m'])
        if key not in expected:
            raise ValueError('unexpected cell')
        expected.remove(key)
        a = counts(r,sizes.get(scope,288 if visual else 320),controls)
        if visual and c not in EXTRA:
            if any(a[k]!=int(ref[scope,c,d][k]) for k in ('unknown','wrong','unavailable')):
                raise ValueError('optical support mismatch')
        elif not visual and a['valid']+a['outside']!=a['windows']:
            raise ValueError('missing analytical station')
        index[key] = a,r
    if expected:
        raise ValueError('missing elevation results')
    n = 0
    for (scope,c,s,d,b),(a,r) in index.items():
        if c in controls:
            q = index[scope,controls[c],s,d,b][0]
            if a['quiet']!=q['valid']-q['confirmed']:
                raise ValueError('unmatched control')
        if scope!='all':
            continue
        if b==0.:
            n += a['windows']
        else:
            p,old = index[scope,c,s,d,CAPS[CAPS.index(b)-1]]
            if (any(a[k]>p[k] for k in ('confirmed','raw','signed')) or a['covered']<p['covered']
                    or any(a[k]!=p[k] for k in ('valid','unknown','wrong','unavailable','outside'))
                    or any(r[k]!=old[k] for k in r if k.startswith(('error_m','critical_m')))
                    or a['valid'] and any(float(r[k])<float(old[k]) for k in ('width_m_p50','width_m_p95'))):
                raise ValueError('sensitivity is not nested')
        if b==50 and s==3:
            for group in parts:
                if any(a[k]!=sum(index[g,c,s,d,b][0][k] for g in group) for k in FIELDS):
                    raise ValueError('partitions do not add up')
    if n!=manifest['windows'] or n!=(10368 if visual else 54720):
        raise ValueError('unexpected window count')
    return n


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', choices=('analytical','recorded'))
    print('Verified elevation windows', verify(p.parse_args().source))
