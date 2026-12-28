"""Check camera calibration study tables without external packages or footage."""
import csv
from math import isfinite
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def read(name,keys):
    data={}
    with (ROOT/(name+'.csv')).open(newline='') as file:
        for row in csv.DictReader(file):
            key=tuple(row.pop(k) for k in keys)
            if key in data or None in row or None in row.values():
                raise ValueError(f'invalid row in {name}')
            values={k:float(v) if v else None for k,v in row.items()}
            if not all(v is None or (isfinite(v) and v>=0.) for v in values.values()):
                raise ValueError(f'invalid metric in {name}')
            data[key]=values
    return data


def check_resection():
    data=read('resection_trials',['capture','case','policy'])
    cases=('spread','mislabel','noisy','strip','single_depth','biased','independent')
    for group,takes,epochs in [('live',18,180),('sequential',25,268)]:
        for case in cases:
            for policy in ('surveyed','free','unmoved','as_is'):
                if policy=='as_is' and case!='spread':
                    continue
                n=1 if policy=='as_is' else 3
                r=data.pop((group,case,policy))
                if not (r['rejected']<=r['takes']==takes*n and r['checks']<=r['takes']
                        and r['outside20']<=r['scored']
                        and r['scheduled']==epochs*n==r['scored']+r['withheld']+r['lost']
                        and (r['median_check_px'] is None)==(r['checks']==0)
                        and (r['along_m_abs_p50'] is None)==(r['scored']==0)):
                    raise ValueError('invalid calibration counts')
    if data:
        raise ValueError('unexpected calibration setting')


def check_transfer():
    keys=['sky','motion']
    a,b=[read(name,keys) for name in ('reference_trials','skyline_trials')]
    for sky,n in [('backlight',4),('cold-front',2),('high-noon',1),('sunset',11)]:
        for change in ('in','out','repeat'):
            x,y=a.pop((sky,change)),b.pop((sky,change))
            for r in (x,y):
                if not (r['accepted']<=r['takes']==n
                        and r['within2']<=r['accepted_checks']<=r['check_pairs']
                        and r['before_outside20']<=r['before_scored']<=r['scheduled']
                        and r['after_outside20']<=r['after_scored']<=r['scheduled']-r['withheld']):
                    raise ValueError('inconsistent image registration')
            if any(x[k]!=y[k] for k in x if k.startswith('before_') or k=='scheduled'):
                raise ValueError('image transfer baselines changed')
    if a or b:
        raise ValueError('unexpected transfer case')


def check_dynamic():
    controls={}
    paired=('predict10','buffer10')
    for method,variants in [('skyline',('every','hold5','hold2')),('flow',paired),('auto',paired)]:
        data=read(method+'_dynamic',['condition','policy'])
        for policy in ('nominal','untracked','hold10',*variants):
            all_rows=data.pop(('all',policy))
            skies=[data.pop((sky,policy)) for sky in
                   ('backlight','cold-front','high-noon','sunset','three-decks')]
            for key in ('takes','frames','registered','mirrored','mirror_pass','baseline','scored','outside20'):
                if all_rows[key]!=sum(r[key] for r in skies):
                    raise ValueError('condition subtotal does not match overall')
            if not (all_rows['takes']==29 and all_rows['baseline']==268):
                raise ValueError('changed replay set')
            for r in [all_rows,*skies]:
                if not (r['mirror_pass']<=r['mirrored']<=r['frames']
                        and r['registered']<=r['frames'] and r['median_ms']<=r['p95_ms']
                        and r['outside20']<=r['scored']<=r['baseline']):
                    raise ValueError('invalid dynamic totals')
            if policy in ('nominal','untracked'):
                values={k:v for k,v in all_rows.items() if k not in
                        ('median_ms','p95_ms','frames','registered','mirror_pass')}
                if controls.setdefault(policy,values)!=values:
                    raise ValueError('baseline changed between trackers')
        if data:
            raise ValueError('unexpected dynamic case')


if __name__=='__main__':
    check_resection()
    check_transfer()
    check_dynamic()
    print('Verified 44 survey, 24 registration and 96 motion rows')
