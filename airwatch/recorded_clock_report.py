"""Summarize clock and displacement decisions at one fixed point in each image replay."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .recorded_clock_campaign import protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    lookup = {(r['case'],r['duration'],r['bound']):r for r in rows}
    for r in rows:
        c,d,b = r['case'],r['duration'],r['bound']
        control = lookup['noisy',d,b]
        fixed = lookup[c,d,0.]
        yield dict(spec,**r,weather=weather,phase=phase,actor=actor,
                   quiet=control['valid'] and not control['alert'],
                   fixed_hit=fixed['valid'] and fixed['alert'])


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    if protocol(source,plan['repeats'])!=plan:
        raise ValueError('different implementation or inputs')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('changed camera record')
    data = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate,partial):
        data.extend(pair(spec,rows))
    return data


def aggregate(group):
    if len({(r['clip'],r['seed']) for r in group})!=len(group):
        raise ValueError('duplicate comparison')
    valid = [r for r in group if r['valid']]
    hits = [r for r in valid if r['alert']]
    absent = [r for r in group if r['link']=='unavailable']
    errors = [r for r in valid if r['error_m'] is not None]
    out = dict(windows=len(group),clips=len({r['clip'] for r in group}),
               unavailable=len(absent),warmup=sum(r['status']=='warming_up' for r in absent),
               competing=sum(r['status']=='competing' for r in absent),
               unknown=sum(r['link']=='unknown' for r in group),
               wrong=sum(r['link']=='wrong' for r in group),
               rejected=sum(r['link']=='verified' and not r['valid'] for r in group),
               valid=len(valid),conditional=sum(r['status']=='conditional' for r in valid),
               raw=sum(r['alert'] for r in group),confirmed=len(hits),
               quiet=sum(r['quiet'] for r in group),paired=sum(r['quiet'] for r in hits),
               gained=sum(not r['fixed_hit'] for r in hits),
               lost=sum(r['fixed_hit'] and not (r['valid'] and r['alert']) for r in group),
               covers=sum(r['cover'] for r in valid),excludes=sum(r['excludes'] for r in valid),
               full_domain=sum(r['width_s']==2*r['bound'] for r in valid),
               within_5m=sum(r['error_m']<=5. for r in errors))
    for key,subset in [('decision_s',valid),('width_s',valid),('error_m',errors),('up_error_m',errors)]:
        quantiles(out,key,[r[key] for r in subset])
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['weather'],r['phase'],r['actor']):
            groups[scope,r['case'],r['duration'],r['bound']].append(r)
    for (scope,c,d,b),group in sorted(groups.items()):
        yield dict(scope=scope,case=c,duration=d,bound=b,**aggregate(group))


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
        keys = ('duration','case','windows','unavailable','wrong','unknown','valid','paired','excludes')
        print(*keys)
        for r in summarize([x for x in data if x['seed']<n]):
            if r['scope']=='all' and r['bound']:
                print(*(r[k] for k in keys))
