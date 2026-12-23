"""Verify the analytical ramp archive and its common-control denominators offline."""
import math
from itertools import product

from .check_archive import METRICS, read, rows, verify_files

CONDITIONS = ('matched','larger_noise','switch','rough_bearing','combined')
CASES = ('noisy','delay','side025','side05','side1','side2','rise05','rise1',
         'east1','north1','radial25','side1_delay')
NULL = ('noisy','delay','radial25')
METHODS = ('nominal','roughness','fast','peak','buffered')
PHASES = ('rotation','liftoff','crosswind','downwind','base','final','flare','exit')
DURATIONS = (8,16,30)
CLOCKS = ('common','step')
BASIC = ('windows','early','raw','quiet','paired')
POSITION = (*BASIC,'by_5s','by_10s','by_20s','by_30s','by_45s')
TREND = (*BASIC,'final','common_quiet','mean_only','trend_only','both','neither','earlier',
         'rate_within_025','rate_within_05','target_above_floor','aligned_rate','aligned_final')


def quantiles(r,field,n):
    x,y = r[field+'_p50'],r[field+'_p95']
    if (int(r[field+'_n'])!=n or not n and (x or y)
            or n and not 0<=float(x)<=float(y)<math.inf
            or n and field in ('lead_s','time_s') and float(y)>=60):
        raise ValueError('bad conditional percentiles')


def counts(r,fields,n):
    a = {k:int(r[k]) for k in fields}
    c = r['case']
    if (a['windows']!=n or any(not 0<=v<=n for v in a.values())
            or a['paired']>min(a['raw'],a['quiet']) or a['early']+a['quiet']>n
            or c in NULL and a['paired'] or c not in NULL and a['paired']<a['raw']+a['quiet']-n):
        raise ValueError('invalid paired window counts')
    quantiles(r,'time_s',a['paired'])
    return a


def check_grid(positions,trends,per_actor=4):
    n = 5*per_actor
    total = n*len(PHASES)
    pos = {}
    grid = set(product(CONDITIONS,['all'],CASES,METHODS))
    grid.update(product(['matched'],PHASES,CASES,['fast']))
    for r in positions:
        key = condition,scope,c,m = r['condition'],r['scope'],r['case'],r['method']
        if key not in grid:
            raise ValueError('incorrect position grid')
        grid.remove(key)
        a = counts(r,POSITION,total if scope=='all' else n)
        if not a['by_5s']<=a['by_10s']<=a['by_20s']<=a['by_30s']<=a['by_45s']<=a['paired']:
            raise ValueError('inconsistent position deadlines')
        for field in ('change_m','transverse_m','mean_error_m','current_error_m'):
            quantiles(r,field,a['paired'])
        if a['paired'] and any(float(r['transverse_m_'+k])>float(r['change_m_'+k]) for k in ('p50','p95')):
            raise ValueError('projection too large')
        pos[key] = a
    if grid:
        raise ValueError('missing position panel')
    for (condition,scope,c,m),a in pos.items():
        b = pos[condition,scope,'delay' if c in ('delay','side1_delay') else 'noisy',m]
        if (a['early']!=pos[condition,scope,'noisy',m]['early'] or a['quiet']!=b['quiet']
                or a['quiet']>a['windows']-b['raw']
                or a['quiet']<a['windows']-b['early']-b['raw']):
            raise ValueError('position control mismatch')
        if scope=='all' and condition=='matched' and m=='fast':
            if any(a[k]!=sum(pos[condition,g,c,m][k] for g in PHASES) for k in POSITION):
                raise ValueError('phase totals mismatch')
    trend = {}
    rates = {}
    grid = set(product(CONDITIONS,CASES,METHODS,DURATIONS,CLOCKS))
    for r in trends:
        key = condition,c,m,d,clock = r['condition'],r['case'],r['method'],int(r['duration']),r['clock']
        if key not in grid:
            raise ValueError('incorrect trend grid')
        grid.remove(key)
        a = counts(r,TREND,total)
        p = pos[condition,'all',c,m]
        shared = a['common_quiet']
        if (not max(0,a['quiet']+p['quiet']-total)<=shared<=min(a['quiet'],p['quiet'])
                or a['final']>a['paired'] or a['earlier']>a['both']
                or sum(a[k] for k in ('neither','mean_only','trend_only','both'))!=(0 if c in NULL else shared)
                or not p['paired']-(p['quiet']-shared)<=a['mean_only']+a['both']<=p['paired']
                or not a['paired']-(a['quiet']-shared)<=a['trend_only']+a['both']<=a['paired']
                or not a['rate_within_025']<=a['rate_within_05']
                or not a['aligned_final']<=a['aligned_rate']<=a['target_above_floor']
                or a['aligned_final']>a['final'] or c in NULL and a['target_above_floor']):
            raise ValueError('invalid shared measurement counts')
        quantiles(r,'error_mps',total)
        quantiles(r,'lead_s',a['earlier'])
        fixed = tuple(a[k] for k in ('rate_within_025','rate_within_05','aligned_rate','target_above_floor'))
        fixed += r['error_mps_p50'],r['error_mps_p95']
        if rates.setdefault((condition,c,d),fixed)!=fixed:
            raise ValueError('threshold changed point estimates')
        trend[key] = a
    if grid:
        raise ValueError('missing slope panel')
    for (condition,c,m,d,clock),a in trend.items():
        b = trend[condition,'delay' if c in ('delay','side1_delay') else 'noisy',m,d,clock]
        if (a['early']!=trend[condition,'noisy',m,d,clock]['early'] or a['quiet']!=b['quiet']
                or not total-b['early']-b['raw']<=a['quiet']<=total-b['raw']
                or clock=='step' and a['raw']>trend[condition,c,m,d,'common']['raw']):
            raise ValueError('trend control mismatch')
    return len(CONDITIONS)*total*len(CASES)


def verify(root=METRICS):
    folder = root/'ramp_860'
    verify_files(folder)
    m = read(folder/'manifest.json')
    p = m['plan']
    if (p['experiment']!='ramp860' or p['split']!='development' or p['hz']!=5 or p['fps']!=30
            or p['repeats']!=4 or p['before']!=36 or p['after']!=60 or m['stations']!=800
            or p['bound_s']!=.25 or p['multiplier']!=4. or len(set(p['actors']))!=5
            or any(tuple(p[k])!=v for k,v in [('methods',METHODS),('conditions',CONDITIONS),
                ('phases',PHASES),('cases',CASES),('durations',DURATIONS),('clocks',CLOCKS)])):
        raise ValueError('incorrect ramp plan')
    return check_grid(rows(folder/'positions.csv'),rows(folder/'trends.csv'))


if __name__=='__main__':
    print('Verified ramp cases',verify())
