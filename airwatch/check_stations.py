"""Independently recover calibration and strict multi-condition station totals."""
from collections import defaultdict
from itertools import product
import math

from .check_archive import METRICS,read,rows,verify_files
from .check_region import METHODS,verify as verify_region


def reconcile(data,summary,plan):
    keys = set(product(range(8),plan['actors'],plan['phases'],METHODS,[0.,.25]))
    panels = defaultdict(list)
    for r in data:
        key = (int(r['seed']),r['actor'],r['phase'],r['method'],float(r['bound']))
        if key not in keys:
            raise ValueError('wrong station key')
        keys.remove(key)
        a = {k:float(r[k]) for k in ('control_radius','control_peak','all_radius','side25','up10','drift2')}
        if (not all(0<=x<math.inf for x in a.values()) or
                not a['control_peak']<=a['control_radius']<=a['all_radius']):
            raise ValueError('invalid station maxima')
        split = 'calibration' if key[0]<4 else 'diagnostic'
        panels[split,key[3],key[4]].append(a)
    if keys:
        raise ValueError('missing station')
    arms = set(product(panels,('fixed','tuned')))
    for r in summary:
        m,b = r['method'],float(r['bound'])
        key = (r['split'],m,b)
        if (key,r['rule']) not in arms:
            raise ValueError('wrong calibration summary')
        arms.remove((key,r['rule']))
        x = 4. if r['rule']=='fixed' else sorted(a['control_radius'] for a in panels['calibration',m,b])[152]
        if float(r['threshold'])!=x:
            raise ValueError('threshold does not reproduce')
        data = panels[key]
        expected = dict(stations=160,quiet=sum(a['control_peak']<=x for a in data),
                        all_covered=sum(a['all_radius']<=x for a in data),
                        control_covered=sum(a['control_radius']<=x for a in data))
        for target in ('side25','up10','drift2'):
            expected[target] = sum(a['control_peak']<=x<a[target] for a in data)
        if len(data)!=160 or any(int(r[k])!=v for k,v in expected.items()):
            raise ValueError('inconsistent joint station totals')
    if arms:
        raise ValueError('missing calibration summary')
    return sum(map(len,panels.values()))


def verify(root=METRICS):
    verify_region(root)
    folder = root/'stations_847'
    verify_files(folder)
    original = read(root/'region_847'/'manifest.json')
    if read(folder/'manifest.json')['source']!=original['rows']:
        raise ValueError('different analytical inputs')
    return reconcile(rows(folder/'stations.csv'),rows(folder/'summary.csv'),original['plan'])


if __name__=='__main__':
    print('Verified joint station panels',verify())
