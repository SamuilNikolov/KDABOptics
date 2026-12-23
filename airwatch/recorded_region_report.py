"""Audit region coverage on verified images and the cost of calibration warmup."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .recorded_region_campaign import ERRORS,LATE,STATES,protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    controls = {r['method']:r for r in rows if r['case']=='noisy'}
    for r in rows:
        c = controls[r['method']]
        quiet = c['counts'].get('verified',0)>0 and not c['early'] and c['raw_s'] is None
        yield dict(spec,**r,actor=actor,weather=weather,phase=phase,quiet=quiet)


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    if plan!=protocol(source,plan['repeats']):
        raise ValueError('changed region study definition')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('changed image record')
    data = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate,partial):
        data.extend(pair(spec,rows))
    return data


def aggregate(group):
    if len({(r['seed'],r['clip']) for r in group})!=len(group):
        raise ValueError('duplicate comparison')
    counts = {k:sum(r['counts'].get(k,0) for r in group) for k in STATES+ERRORS}
    eligible = [r for r in group if r['counts'].get('verified',0)]
    complete = [r for r in eligible if r['counts']['verified']==45]
    settled = [r for r in group if r['late_n']]
    confirmed = [r for r in group if r['verified_s'] is not None]
    hits = [r for r in confirmed if r['quiet']]
    out = dict(windows=len(group),clips=len({r['clip'] for r in group}),**counts,
               eligible=len(eligible),complete=len(complete),
               available_covered=sum(not r['counts'].get('uncovered',0) for r in eligible),
               fully_covered=sum(not r['counts'].get('uncovered',0) for r in complete),
               settled=len(settled),settled_samples=sum(r['late_n'] for r in settled),
               early=sum(r['early'] for r in group),raw=sum(r['raw_s'] is not None for r in group),
               confirmed=len(confirmed),quiet=sum(r['quiet'] for r in group),paired=len(hits),
               paired_2s=sum(r['verified_s']<=2. for r in hits),
               paired_5s=sum(r['verified_s']<=5. for r in hits))
    quantiles(out,'delay_s',[r['verified_s'] for r in hits])
    for k in LATE:
        quantiles(out,k,[r[k] for r in settled])
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor'],r['phase'],r['weather']):
            groups[scope,r['case'],r['method']].append(r)
    for (scope,c,m),group in sorted(groups.items()):
        yield dict(scope=scope,case=c,method=m,**aggregate(group))


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source,folder)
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
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.source,args.folder,args.publish)
    else:
        data = collect(args.source,args.folder,True)
        n = len({(r['clip'],r['seed']) for r in data})//24
        print('Complete repeats',n)
        keys = ('case','method','windows','eligible','complete','fully_covered','verified','uncovered',
                'raw','confirmed','paired','paired_2s')
        print(*keys)
        for r in summarize([x for x in data if x['seed']<n]):
            if r['scope']=='all' and r['case'] in ('side25','noisy','up10'):
                print(*(r[k] for k in keys))
