"""Check published ground-reference counts without video or extra packages."""
import csv
import math
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def load(name,keys):
    data={}
    with (BASE/(name+'.csv')).open(newline='') as f:
        for row in csv.DictReader(f):
            key=tuple(row.pop(k) for k in keys)
            if key in data or None in row or None in row.values():
                raise ValueError('malformed or duplicate record')
            parsed={k:(v if k=='status' else float(v) if v else None) for k,v in row.items()}
            if any(not math.isfinite(v) for v in parsed.values() if isinstance(v,float)):
                raise ValueError('non-finite result')
            data[key]=parsed
    return data


def check():
    pixels=load('surface_trials',['case','tolerance_m'])
    field=load('surface_field',['window','light','mode','tolerance_m'])
    original=load('flare_replay',['condition','method'])
    n=len(field)+len(pixels)
    limits=('0.05','0.075','0.1','0.15')
    for case in ('clear','zoom','rain_streaks','glare','blocked','paint_ends','no_band',
                 'lost_band','parallel','small_switch','switched_edge','joint_switch',
                 'paint_switch','small_joint'):
        last=None
        for limit in limits:
            r=pixels.pop((case,limit))
            if not (r['start']==92 and r['passes']==16 and r['scheduled']==r['passes']*20
                    and r['passes']==sum(r[k] for k in ('sparse','unstable','switch','fit','accepted'))
                    and 8*r['accepted']<=r['released']<=20*r['accepted']
                    and r['before_fit']<=r['passes']
                    and r['raw_over_20cm']<=r['raw']<=r['scheduled']
                    and r['over_20cm']<=r['released']
                    and all((r[k] is None)==(r['accepted']==0) for k in (
                        'error_m_p50','error_m_p95','time_ms_p50','time_ms_p95'))):
                raise ValueError('invalid simulated counts')
            if last and (r['accepted']<last['accepted'] or r['released']<last['released']
                         or r['switch']>last['switch'] or r['before_fit']!=last['before_fit']
                         or r['raw']!=last['raw']):
                raise ValueError('threshold series inconsistent')
            last=r
    for name in ('early','later','mixed','changed'):
        for key,ref in original.items():
            for limit in limits:
                r=field.pop((name,*key,limit))
                accepted=r['status']=='accepted'
                if not (r['frames']==32 and r['rollout']==(13 if name=='changed' else 7)
                        and r['approach_checks']<=r['frames'] and r['ground_checks']<=r['rollout']
                        and r['released']<=r['approach_checks'] and r['raw']<=r['frames']
                        and accepted==(r['released']>=8)==(r['speed_mps'] is not None)==(r['zero_ms'] is not None)
                        and (accepted or r['released']==0)):
                    raise ValueError('invalid field counts')
                if name=='early' and (r['raw']!=ref['raw_heights'] or r['before_ms']!=ref['zero_minus_smoke_ms']):
                    raise ValueError('original comparison changed')
                if accepted and (r['ground_checks']<5 or abs(r['change_m'])>float(limit)+.00005):
                    raise ValueError('unsafe release')
    if field or pixels:
        raise ValueError('unexpected rows')
    return n


if __name__=='__main__':
    print(f'verified {check()} ground reference rows')
