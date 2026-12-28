"""Verify published strip-motion scores with the Python standard library."""
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'docs'/'metrics'/'strip_motion'


def read_table(path):
    with path.open(newline='',encoding='utf8') as src:
        return list(csv.DictReader(src))


def verify(table, which):
    camera = read_table(table/f'{which}_camera.csv')
    response = read_table(table/f'{which}_comparison.csv')
    views = {r['view'] for r in camera}
    if len(views)!={'development':14,'evaluation':10}[which]:
        raise ValueError('incomplete split')
    profiles = {'center','age','gaps','short_gap'}
    paired = {'lateral','drift','slow','pointing','age_drift'}
    expected = {(view,p,str(side)) for view in views for p in profiles|paired
                for side in ((-1,1) if p in paired else (0,))}
    for row in camera:
        expected.remove((row['view'],row['profile'],row['side']))
        if (row['partition']!=which or not 0<=int(row['wrong'])<=int(row['available'])<=131
                or int(row['frames'])!=131 or not 0<float(row['median_sine'])<=1.):
            raise ValueError('invalid camera counts')
        for name,value in row.items():
            if name.startswith(('mae_','p95_')) and not 0<=float(value)<math.inf:
                raise ValueError('invalid error')
    if expected:
        raise ValueError('missing camera rows')
    methods = {'tangent','raw','clock','angle','guard','closure','coverage'}
    expected = {(r['view'],r['profile'],r['side'],method,str(shift))
                for r in camera for method in methods for shift in (0,40,-40)}
    for row in response:
        expected.remove(tuple(row[k] for k in ('view','profile','side','method','shift_m')))
        n,used,alerts,wrong,signed,verified,accurate = (int(row[k]) for k in
            ('trials','scored','alerts','wrong_track','signed','verified','verified_10m'))
        if (row['partition']!=which or not 0<=accurate<=verified<=signed<=alerts<=used<=n
                or not 0<=wrong<=used or signed-verified>wrong or verified+wrong>used
                or (row['shift_m']=='0' and signed) or n!=256
                or not 0<=float(row['total_error_m'])<math.inf):
            raise ValueError('invalid score')
    if expected:
        raise ValueError('missing comparison rows')
    return views,camera,response


def summarize(response,profile,method):
    group = [r for r in response if r['profile']==profile and r['method']==method]
    def total(col,shift):
        return sum(float(r[col]) for r in group if int(r['shift_m'])==shift)
    n = total('trials',0)
    used = total('scored',40)+total('scored',-40)
    return dict(profile=profile,method=method,controls=int(n),
                coverage=round(total('scored',0)/n,5),
                false_per_trial=round(total('alerts',0)/n,5),
                positive_per_trial=round(total('verified',40)/n,5),
                negative_per_trial=round(total('verified',-40)/n,5),
                accurate_per_trial=round((total('verified_10m',40)+total('verified_10m',-40))/(2*n),5),
                shift_mae_m=round((total('total_error_m',40)+total('total_error_m',-40))/used,4)
                if used else None)


if __name__=='__main__':
    dev,_,_=verify(ROOT,'development')
    evaluation,camera,response=verify(ROOT,'evaluation')
    if dev&evaluation:
        raise ValueError('repeated view')
    for profile in dict.fromkeys(r['profile'] for r in camera):
        for method in ('tangent','clock','angle','guard','closure','coverage'):
            print(summarize(response,profile,method))
