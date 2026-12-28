"""Audit two-camera aggregate results with the standard library."""
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'docs'/'metrics'/'pair_motion'
LAYOUTS = [('across',b) for b in (1,30,100,250,500)]+[('along',250)]
SENSORS = ['ideal_b','nominal','timing','pointing','wrong_b']
CASES = [('center',0),('age',0),('slow',-1),('slow',1),('drift',-1),('drift',1)]


def load(part):
    with (ROOT/f'{part}.csv').open(newline='',encoding='utf8') as file:
        rows = list(csv.DictReader(file))
    views = {r['view'] for r in rows}
    if len(views)!={'development':14,'evaluation':10}[part]:
        raise ValueError('wrong view count')
    left = {(view,case,sign,style,orientation,base) for view in views
            for case,sign in CASES for style in SENSORS for orientation,base in LAYOUTS}
    for r in rows:
        left.remove((r['view'],r['case'],int(r['side']),r['sensor'],
                     r['orientation'],int(r['baseline_m'])))
        query,n,bad,total,m,wrong,false,plus,minus,accurate = (
            int(r[key]) for key in ('queries','solved','wrong_queries','trials','scored',
                                    'wrong_trials','false_controls','positive','negative','accurate_shifts'))
        if (r['partition']!=part or query!=131*(1 if r['sensor']=='ideal_b' else 16)
                or not 0<=bad<=n<=query or not 0<=wrong<=m<=total or total!=256
                or not 0<=false<=m or not 0<=plus<=m-wrong or not 0<=minus<=m-wrong
                or not 0<=accurate<=plus+minus or (not n and m)
                or (r['sensor']=='wrong_b' and wrong!=m)):
            raise ValueError('inconsistent counts')
        for key,x in r.items():
            if key.startswith('sum_') and not 0<=float(x)<math.inf:
                raise ValueError('invalid accumulated error')
    if left:
        raise ValueError('incomplete experiment')
    return rows


def summary(rows,case,base=250,style='nominal',direction='across'):
    use = [r for r in rows if r['case']==case and r['sensor']==style
           and r['orientation']==direction and int(r['baseline_m'])==base]
    if not use:
        raise ValueError('empty cell')
    def total(key):
        return sum(float(r[key]) for r in use)
    n,m,k = map(total,('trials','solved','scored'))
    result = dict(case=case,sensor=style,orientation=direction,meters=base,
                  trials=int(n),solved_fraction=round(m/total('queries'),5))
    for key in ('along_m','side_m','up_m','speed_mps'):
        result['mae_'+key] = round(total('sum_'+key)/m,4) if m else None
    for key in ('scored','wrong_trials','false_controls','positive','negative','accurate_shifts'):
        result[key] = round(total(key)/(2*n if key=='accurate_shifts' else n),5)
    result['mae_shift_m'] = round(total('sum_error_m')/k,4) if k else None
    return result


def guard(part):
    views = {r['view'] for r in load(part)}
    cases = [('center',0),('age',0),('pointing',0)]
    cases += [(c,k) for c in ('drift','slow','switch','blend') for k in (-1,1)]
    keys = {(v,c,k,b) for v in views for c,k in cases for b in (-500,-250,-100,100,250,500)}
    with (ROOT/f'guard_{part}.csv').open(encoding='utf8',newline='') as f:
        data = list(csv.DictReader(f))
    grouped = {}
    for row in data:
        key = (row['view'],row['case'],int(row['side']),int(row['baseline_m']))
        arms = grouped.setdefault(key,{})
        if row['method'] in arms or row['partition']!=part:
            raise ValueError('invalid comparison row')
        arms[row['method']] = row
    if set(grouped)!=keys:
        raise ValueError('incomplete continuity experiment')
    for key,arms in grouped.items():
        if set(arms)!={'direct','continuity','joint'}:
            raise ValueError('missing filter')
        limit = [16]+[256]*5+[512]
        for method in ('direct','continuity','joint'):
            row=arms[method]
            counts = [int(row[k]) for k in ('accepted_clips','scored','wrong_trials',
                      'false_controls','positive','negative','accurate_shifts')]
            a,n,wrong,false,plus,minus,hits = counts
            if (int(row['trials'])!=256 or not all(0<=x<=y for x,y in zip(counts,limit))
                    or n>16*a or max(wrong,false)>n or max(plus,minus)>n-wrong
                    or hits>plus+minus or (key[1] in ('switch','blend') and wrong!=n)):
                raise ValueError('filter counts violate subset relationship')
            limit = counts
    return data


if __name__=='__main__':
    dev,test = load('development'),load('evaluation')
    if {r['view'] for r in dev}&{r['view'] for r in test}:
        raise ValueError('split overlap')
    guard('development')
    audit=guard('evaluation')
    for c in ('center','switch','blend','age','pointing'):
        for m in ('direct','continuity','joint'):
            r = [v for v in audit if v['case']==c and v['method']==m and v['baseline_m']=='250']
            print(c,m,{k:sum(int(v[k]) for v in r) for k in
                       ('trials','scored','wrong_trials','false_controls','accurate_shifts')})
    for d,b in LAYOUTS:
        print(summary(test,'center',b,direction=d))
    for profile in ('center','slow','drift','age'):
        for sensor in SENSORS:
            print(summary(test,profile,style=sensor))
