"""Calibrate on paired controls, then report disjoint development diagnostics by condition."""
import argparse
from collections import defaultdict
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .phase_inputs import CONDITIONS
from .recordings import read
from .region_campaign import protocol,schedule,validate
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def collect(folder):
    plan = read(folder/'plan.json')
    if plan!=protocol(8):
        raise ValueError('different analytical design or implementation')
    out = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate):
        controls = {(r['bound'],r['method']):r['peak'] for r in rows if r['case']=='noisy'}
        for r in rows:
            out.append(dict(spec,**r,control=controls[r['bound'],r['method']]))
    return out


def calibrate(data):
    """One maximum per repeated station across all noise settings and both timing controls."""
    grouped = defaultdict(dict)
    for r in data:
        if r['seed']>=4 or r['case'] not in ('noisy','delay'):
            continue
        k = (r['bound'],r['method'],r['actor'],r['phase'],r['seed'])
        key = (r['case'],r['condition'])
        if key in grouped[k]:
            raise ValueError('duplicate control draw')
        grouped[k][key] = r['required']
    scores = defaultdict(list)
    expected = {(c,s) for c in ('noisy','delay') for s in CONDITIONS}
    for (b,m,*_),values in grouped.items():
        if set(values)!=expected:
            raise ValueError('incomplete control station')
        scores[b,m].append(max(values.values()))
    if not scores:
        raise ValueError('no calibration controls')
    thresholds = {}
    for key,values in scores.items():
        n = len(values)
        rank = math.ceil(.95*(n+1))
        if rank>n:
            raise ValueError('insufficient calibration stations')
        thresholds[key] = sorted(values)[rank-1]
    return thresholds


def aggregate(group,threshold):
    if len({(r['actor'],r['phase'],r['seed']) for r in group})!=len(group):
        raise ValueError('overlapping station panels')
    out = dict(windows=len(group),threshold=threshold,comparisons=45*len(group),
               violations=sum(r['violations'] for r in group),
               low_failures=sum(r['low_failures'] for r in group),
               high_failures=sum(r['high_failures'] for r in group))
    for prefix,value in [('fixed',4.),('tuned',threshold)]:
        out[prefix+'_covered'] = sum(r['required']<=value for r in group)
        out[prefix+'_alerts'] = sum(r['peak']>value for r in group)
        out[prefix+'_quiet'] = sum(r['control']<=value for r in group)
        out[prefix+'_paired'] = sum(r['peak']>value>=r['control'] for r in group)
    quantiles(out,'fixed_delay_s',[r['first_s'] for r in group if r['peak']>4.>=r['control']])
    for name in ('initial_scale','final_scale','late_scale_m','required','late_lower_m','late_upper_m',
                 'late_error_m','late_truth_m'):
        quantiles(out,name,[r[name] for r in group])
    return out


def summarize(data):
    thresholds = calibrate(data)
    groups = defaultdict(list)
    for r in data:
        split = 'calibration' if r['seed']<4 else 'diagnostic'
        groups[split,r['condition'],r['case'],r['bound'],r['method']].append(r)
    for (split,s,c,b,m),group in sorted(groups.items()):
        yield dict(split=split,condition=s,case=c,bound=b,method=m,**aggregate(group,thresholds[b,m]))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.folder,args.publish)
    else:
        for r in summarize(collect(args.folder)):
            if r['split']=='diagnostic' and r['bound'] and r['case'] in ('noisy','side25'):
                print(*(r[k] for k in ('condition','case','method','threshold','windows','fixed_covered',
                                       'tuned_covered','fixed_alerts','tuned_alerts','tuned_paired')))
