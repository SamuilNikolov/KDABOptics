"""Independent table, geometry and simultaneous precision checks using Python alone."""
from collections import Counter
from itertools import product
from math import hypot,isclose,isfinite

from .check_archive import METRICS,read,rows,verify_files
from .check_gate import TYPES,METHODS,CONTROLS,SETTINGS,CASES,exposure,shifts
from .release_precision import contrasts,PRIMARY,TAIL

PLAN = METRICS.parent/'CONFIRM_903_904.json'
N = dict(circuit=1600,maneuver=1620)
JOBS = dict(controls=4500,shifts=3220)


def inventory(data):
    expected = set()
    for f,cells,repeats in [
            ('circuit',(TYPES,('rotation','liftoff','crosswind','downwind','base','final','flare','exit')),40),
            ('maneuver',(('near','medium','far'),('approach','crossing','recede'),('slow','fast')),90)]:
        expected.update((f,'/'.join(c),i) for c in product(*cells) for i in range(1000,1000+repeats))
    sizes = Counter()
    for a in data:
        key = f,cell,i = a['family'],a['cell'],int(a['replicate'])
        if key not in expected or int(a['sign'])!=(-1)**i or not 0<=int(a['redraws'])<128:
            raise ValueError('unexpected station')
        expected.remove(key)
        x,y,z = float(a['range_m']),float(a['aspect_deg']),float(a['speed_mps'])
        if (not 0.<x or not 0<=y<=180. or not 0<=z or not all(map(isfinite,(x,y,z)))
                or bool(a['station_s'])!=(f=='circuit') or bool(a['ground_range_m'])!=(f=='maneuver')):
            raise ValueError('bad geometry')
        if f=='maneuver':
            d,aspect,speed = cell.split('/')
            lo,hi = dict(near=(900,1400),medium=(1800,2700),far=(3200,5200))[d]
            al,ah = dict(approach=(0,35),crossing=(60,120),recede=(145,180))[aspect]
            sl,sh = dict(slow=(26,43),fast=(60,82))[speed]
            if (not lo<=float(a['ground_range_m'])<=hi or not al<=y<=ah or not sl<=z<=sh
                    or not 10<=float(a['period_s'])<=16 or not 2<=float(a['lateral_mps2'])<=5
                    or not 80<=float(a['height_m'])<=480
                    or not isclose(x,hypot(float(a['ground_range_m']),float(a['height_m'])),abs_tol=1.e-8)):
                raise ValueError('off-grid geometry')
        for label in ('range_lt1500' if x<1500 else 'range_1500to2999' if x<3000 else 'range_ge3000',
                      'aspect_nose' if y<45 else 'aspect_side' if y<135 else 'aspect_tail',
                      'speed_lt50' if z<50 else 'speed_ge50'):
            sizes[f,label] += 1
    if expected:
        raise ValueError('missing stations')
    return sizes


def precision(summary,table,method):
    for r,s in zip(contrasts(summary,method),table,strict=True):
        if set(r)!=set(s) or any(str(v)!=str(s[k]) for k,v in r.items() if not isinstance(v,float)):
            raise ValueError('unexpected contrast')
        if any(not abs(float(s[k])-v)<1.e-12 for k,v in r.items() if isinstance(v,float)):
            raise ValueError('changed contrast or bounds')


def audit(mode,folder):
    verify_files(folder)
    meta = read(folder/'manifest.json')
    plan = read(PLAN)
    methods = tuple(plan['methods'])
    m = methods[-1]
    tables = {'summary.csv'} if mode=='controls' else {'summary.csv','stations.csv','subgroups.csv','precision.csv'}
    if (set(meta['lf_tables'])!=tables or meta['plan']!=dict(plan,mode=mode)
            or meta['jobs']!=JOBS[mode] or plan['split']!='prospective'
            or plan['winner']['method']!=m or m not in METHODS[3:]
            or methods!=('angle60',m.split('_')[0],m)
            or plan['primary']!=[list(x) for x in PRIMARY] or plan['tail']!=TAIL
            or plan['settings']!=list(SETTINGS) or plan['controls']!=list(CONTROLS)
            or plan['cases']!=[list(x) for x in CASES]):
        raise ValueError('different confirmation plan')
    data = rows(folder/'summary.csv')
    if mode=='controls':
        return exposure(data,methods,60)
    total = shifts(data,rows(folder/'subgroups.csv'),inventory(rows(folder/'stations.csv')),methods,N)
    precision(data,rows(folder/'precision.csv'),m)
    return total


if __name__=='__main__':
    for mode,folder in [('controls','confirm_903'),('shifts','confirm_904')]:
        print(mode,audit(mode,METRICS/folder))
