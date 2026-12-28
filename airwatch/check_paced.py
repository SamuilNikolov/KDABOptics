"""Reconcile paced worker counts, reported deadlines and optical timestamp alternatives."""
import csv
from math import isfinite
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'
MODES=('fifo','latest','stride20')
POLICIES=('exact','wait50','wait100','project0','project50','project100')
CLOCKS=('exposure','dispatch','completion')


def load(path,keys,floats):
    data={}
    with path.open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in keys)
            if key in data or None in row or None in row.values():
                raise ValueError('malformed summary')
            values={k:(None if v=='' else float(v) if k in floats else int(v)) for k,v in row.items()}
            if any(v is not None and (v<0 or not isfinite(v)) for v in values.values()):
                raise ValueError('invalid metric')
            data[key]=values
    return data


def check_paced(path):
    times=('waiting_p95_ms','service_p95_ms','lag_p95_ms','lag_max_ms')
    errors=('mae_along_m','mae_speed_mps','mae_height_m')
    data=load(path,('mode','block','policy'),times+errors)
    if len(data)!=72:
        raise ValueError('expected 72 groups')
    for (mode,block,policy),r in data.items():
        base=data[mode,block,'exact']
        if not (mode in MODES and block in ('0','1','2','all') and policy in POLICIES
                and r['takes']==(12 if block=='all' else 4)
                and r['arrivals']==data['fifo',block,'exact']['processed']
                and r['processed']<=r['arrivals'] and r['processed']>=max(r['registered'],r['late100'])
                and r['lag_p95_ms']<=r['lag_max_ms'] and r['lag_p95_ms']>=max(r['waiting_p95_ms'],r['service_p95_ms'])
                and r['queries']==131*r['takes']>=r['positions']+r['unsupported']
                and r['positions']>=max(r['extrapolated'],r['outside20'])
                and r['positions']>=r['held_called']>=r['instant_called']>=r['instant_correct']
                and r['held_called']>=r['held_correct']>=r['instant_correct']
                and (policy.startswith('project') or not r['extrapolated'])
                and r['draws']==256*r['takes']>=r['usable']
                and r['usable']>=max(r['ahead_correct'],r['behind_correct'],r['false_direction'])
                and all((r[k] is None)==(r['positions']==0) for k in errors)
                and all(r[k]==base[k] for k in (*times,'arrivals','processed','late100','registered'))):
            raise ValueError('invalid worker summary '+str((mode,block,policy)))
        if block=='all':
            parts=[data[mode,str(i),policy] for i in range(3)]
            for k in r:
                if k in times:
                    continue
                if k in errors:
                    if r['positions']:
                        value=sum((x[k] or 0.)*x['positions'] for x in parts)/r['positions']
                        if abs(r[k]-value)>.000011:
                            raise ValueError('aggregate MAE mismatch')
                elif r[k]!=sum(x[k] for x in parts):
                    raise ValueError('block sum mismatch')
    return data

def check_transitions(path,jobs):
    from itertools import combinations
    means=[s+'_'+metric for s in ('before','after') for metric in ('along_m','height_m','speed_mps')]
    rows=load(path,('before','after','policy','config'),means)
    if len(rows)!=90:
        raise ValueError('incomplete matched schedules')
    for left,right in combinations(MODES,2):
        for policy in POLICIES:
            a=jobs[left,'all',policy]
            b=jobs[right,'all',policy]
            whole=rows[left,right,policy,'all']
            partial=[rows[left,right,policy,k] for k in ('climb','crossing','departure','raised')]
            for group in [whole,*partial]:
                n=12 if group is whole else 3
                if group['draws']!=n*256 or group['queries']!=n*131:
                    raise ValueError('wrong group size')
                if any((group[k] is None)!=(group['positions_both']==0) for k in means):
                    raise ValueError('inconsistent shared error')
                for k in ('positions','plus40','minus40'):
                    total=group['queries'] if k=='positions' else group['draws']
                    if sum(group[k+'_'+s] for s in ('both','gained','lost'))>total:
                        raise ValueError('overlapping transition cells')
            for k,v in whole.items():
                if k in means:
                    if v is not None:
                        estimate=sum((r[k] or 0.)*r['positions_both'] for r in partial)/whole['positions_both']
                        if abs(v-estimate)>.000011:
                            raise ValueError('shared mean mismatch')
                elif v!=sum(r[k] for r in partial):
                    raise ValueError('view subtotal mismatch')
            for k,key in [('positions','positions'),('plus40','ahead_correct'),('minus40','behind_correct')]:
                if (a[key]!=whole[k+'_both']+whole[k+'_lost']
                        or b[key]!=whole[k+'_both']+whole[k+'_gained']):
                    raise ValueError('transition count mismatch')
    return len(rows)


def check(root=ROOT):
    jobs=check_paced(root/'paced.csv')
    times=('eligible_s_p50','eligible_s_p95')
    errors=('midpoint_abs_m_p50','midpoint_abs_m_p95')
    data=load(root/'paced_clocks.csv',('mode','policy','clock','shift_m'),times+errors)
    if len(data)!=54:
        raise ValueError('expected 54 clock groups')
    for (mode,policy,clock,value),r in data.items():
        shift=int(value)
        base=jobs[mode,'all',policy]
        correct={40:'ahead_correct',-40:'behind_correct',0:None}[shift]
        ref=data[mode,policy,'exposure',value]
        if not (policy in ('exact','wait100') and clock in CLOCKS
                and r['draws']==base['draws']==r['usable']+r['missing']+r['unsupported']
                and r['usable']==base['usable']>=max(r['first_target'],r['wrong_first_direction'])
                and r['usable']>=r['final_target']+r['wrong_final']
                and r['wrong_runs']<=min(r['wrong_final'],base['takes'])
                and r['final_target']-ref['final_target']==r['gained']-r['lost']
                and all(r[k]==ref[k] for k in times)
                and all((r[k] is None)==(r['usable']==0) for k in times+errors)):
            raise ValueError('invalid timing comparison')
        if shift:
            if not (r['right_direction_by3s']<=r['right_direction_by5s']<=r['usable']
                    and ref['final_target']==base[correct]):
                raise ValueError('timed direction totals')
        elif (ref['wrong_final']!=base['false_direction']
              or any(r[k] is not None for k in ('right_direction_by3s','right_direction_by5s'))):
            raise ValueError('zero control mismatch')
        if clock=='exposure' and (r['gained'] or r['lost']):
            raise ValueError('nonzero self transition')
    return len(jobs)+len(data)+check_transitions(root/'paced_transitions.csv',jobs)


if __name__=='__main__':
    print('Verified',check(),'camera service and timing groups')
