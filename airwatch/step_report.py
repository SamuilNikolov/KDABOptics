"""Audit paired detector windows on archived synthetic tracks, including non-decisions."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .cadence_campaign import schedule
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_campaign import ARMS,ORDERS,check,task

# Detection does not use these case labels. Timing and localization accuracy are
# meaningful only when a discontinuity was actually injected.
NONSTEP = ('clean','noisy','drift2')
# 95th percentile of the Euclidean norm of three independent unit normals.
# The clip distribution is not assumed to obey this model. Test it empirically.
RADIUS95 = 2.7954834829151074


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    base = read(source/'plan.json')
    if (plan['source']!=identifier(base) or plan['orders']!=list(ORDERS)
            or plan['cases']!=list(ARMS) or len(plan['clips'])!=24
            or plan['rates']!=[1,2,5,10] or not 1<=plan['repeats']<=100
            or any(plan[k]!=base[k] for k in ('clips','rates','repeats'))):
        raise ValueError('unpaired study plans')
    for name,checksum in plan['clips'].items():
        if digest(source/(name+'.json'))!=checksum:
            raise ValueError('changed optical input')
    tag = identifier(plan)
    tasks = list(schedule(plan['clips'],plan['repeats']))
    expected = [f'{i:05d}.json' for i in range(len(tasks))]
    actual = sorted(p.name for p in (folder/'jobs').glob('*.json'))
    if actual!=(expected[:len(actual)] if partial else expected):
        raise ValueError('incomplete or unexpected set of step blocks')
    if sorted(p.name for p in (source/'jobs').glob('*.json'))!=expected:
        raise ValueError('source inventory changed')
    rows = []
    for j,path in enumerate(actual):
        key,reference = task(source,plan,tag,j,tasks[j])
        rows.extend(check(read(folder/'jobs'/path),key,reference))
    return rows


def quantiles(out,label,values):
    out[label+'_n'] = len(values)
    median,tail = np.percentile(values,[50,95]) if values else (None,None)
    out[label+'_p50'] = None if median is None else round(float(median),5)
    out[label+'_p95'] = None if tail is None else round(float(tail),5)


def counts(group):
    """Count first decisions. The union is a diagnostic, not a visual confirmation."""
    prior = [r['baseline'] for r in group]
    alerts = [r['alert_s'] is not None for r in prior]
    guarded = [r['guarded_delay_s'] is not None for r in group]
    both = sum(a and b for a,b in zip(alerts,guarded,strict=True))
    union = sum(alerts)+sum(guarded)-both
    step = group[0]['case'] not in NONSTEP
    aligned = [r for r in group if r['event_aligned'] and step]
    linked = [r for r in aligned if r['correct_link']]
    corroborated = [r for r in linked if r['time_guarded'] and r['support']]
    gains = [r['baseline']['alert_s']-r['guarded_delay_s'] for r in group
             if r['baseline']['alert_s'] is not None and r['guarded_delay_s'] is not None]
    out = dict(windows=len(group),clips=len({(r['weather'],r['phase'],r['actor']) for r in group}),
               delivered=sum(r['delivered'] for r in group),eligible=sum(r['eligible'] for r in group),
               baseline_prior=sum(r['prior'] for r in prior),
               baseline_no_evidence=sum(not r['usable'] for r in prior),
               baseline_pre=sum(r['pre_alarm']>0 for r in prior),
               baseline_wrong_link=sum(r['wrong_link']>0 for r in prior),
               baseline_unverified=sum(r['unverified_link']>0 for r in prior),
               baseline=sum(alerts),pre=sum(r['pre']>0 for r in group),
               peak=sum(r['peaks']>0 for r in group),multiple=sum(r['peaks']>1 for r in group),
               guarded=sum(guarded),both=both,baseline_only=sum(alerts)-both,
               guarded_only=sum(guarded)-both,either=union,neither=len(group)-union,
               optical_available=sum(r['opt_status']=='available' for r in group),
               optical_unverified=sum(r['opt_status']=='available' and not r['correct_link'] for r in group),
               support=sum(r['support'] for r in group),
               unverified_support=sum(r['support'] and not r['correct_link'] for r in group),
               guarded_support=sum(r['time_guarded'] and r['support'] for r in group),
               aligned=len(aligned) if step else None,
               guarded_aligned=sum(r['guarded_aligned'] for r in group) if step else None,
               optical_aligned=len(linked) if step else None,
               verified_support=len(corroborated) if step else None,
               verified_and_baseline=sum(r['baseline']['alert_s'] is not None for r in corroborated) if step else None,
               guarded_faster=sum(g>1.e-5 for g in gains),
               within_5m=sum(r['time_guarded'] and r['vector_error_m']<=5 for r in aligned) if step else None,
               optical_within_5m=sum(r['plane_error_m']<=5 for r in corroborated) if step else None)
    quantiles(out,'guarded_delay_s',[r['guarded_delay_s'] for r in group if r['guarded_delay_s'] is not None])
    quantiles(out,'baseline_delay_s',[r['alert_s'] for r in prior if r['alert_s'] is not None])
    quantiles(out,'verified_delay_s',[r['peak_delay_s'] for r in corroborated])
    quantiles(out,'paired_gain_s',gains)
    return out


def accuracy(group):
    """Conditional error at the first peak, never the closest estimate in hindsight."""
    step = group[0]['case'] not in NONSTEP
    aligned = [r for r in group if step and r['event_aligned']]
    guarded = [r for r in aligned if r['time_guarded']]
    linked = [r for r in aligned if r['correct_link']]
    supported = [r for r in linked if r['time_guarded'] and r['support']]
    out = dict(windows=len(group),aligned=len(aligned),guarded_first=len(guarded),
               linked=len(linked),verified_support=len(supported),
               inside_nominal_95=sum(r['scaled_error']<=RADIUS95 for r in aligned))
    for field in ('peak_delay_s','vector_error_m','horizontal_error_m','vertical_error_m',
                  'scaled_error','effective_scale_m'):
        quantiles(out,field,[r[field] for r in aligned])
    for i,field in enumerate(('east_m','north_m','up_m')):
        values = [r[field]-r['expected_enu_m'][i] for r in aligned]
        out[field+'_bias'] = round(float(np.mean(values)),5) if values else None
    quantiles(out,'guarded_vector_m',[r['vector_error_m'] for r in guarded])
    quantiles(out,'linked_plane_m',[r['plane_error_m'] for r in linked])
    quantiles(out,'supported_plane_m',[r['plane_error_m'] for r in supported])
    quantiles(out,'linked_span_m',[r['span_error_m'] for r in linked if r['span_error_m'] is not None])
    return out


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        sign = 'positive' if r['seed']%2==0 else 'negative'
        for scope in ('all',r['weather'],r['phase'],r['actor'],sign):
            groups[scope,r['hz'],r['order'],r['case']].append(r)
    decisions,errors = [],[]
    for (scope,hz,order,case),group in sorted(groups.items()):
        label = dict(scope=scope,hz=hz,order=order,case=case)
        decisions.append(dict(label,**counts(group)))
        if case not in NONSTEP and scope in ('all','positive','negative'):
            errors.append(dict(label,**accuracy(group)))
    return decisions,errors


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    rows = collect(source,folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        for name,items in zip(('decisions','accuracy'),summarize(rows),strict=True):
            path = dest/(name+'.csv')
            table(path,items)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(rows),
                   windows=len(rows),report=digest(Path(__file__)),radius95=RADIUS95,
                   lf_tables={p.name:digest(p) for p in dest.glob('*.csv')}))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--publish',type=Path)
    args = parser.parse_args()
    if args.publish:
        publish(args.source,args.folder,args.publish)
    else:
        rows = collect(args.source,args.folder,partial=True)
        per_seed = 24*4*len(ARMS)*len(ORDERS)
        seeds = len(rows)//per_seed
        print('Completed fits',len(rows),'fully paired repeats',seeds)
        for r in summarize(rows[:seeds*per_seed])[0]:
            if r['scope']=='all' and r['order']==1:
                print(*(r[k] for k in ('hz','case','windows','eligible','baseline','peak',
                                       'guarded','either','verified_support','within_5m')))
