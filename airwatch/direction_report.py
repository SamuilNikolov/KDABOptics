"""Measure sensitivity to direction and scale with the matching position-only control."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .direction_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    controls = {(r['position'],r['orientation'],r['scale']):r for r in rows if r['case']=='nominal'}
    outcomes = {}
    for r in rows:
        p,o,k = r['position'],r['orientation'],r['scale']
        ctrl = controls[p,o,k]
        quiet = bool(ctrl['settled_votes'] and not ctrl['early'] and ctrl['first_s'] is None)
        confirmed = r['verified_s'] is not None and r['settled_s'] is not None
        outcomes[p,o,k,r['case']] = dict(spec,**r,weather=weather,phase=phase,actor=actor,
                                        quiet=quiet,confirmed=confirmed,hit=quiet and confirmed)
    for (p,o,k,c),r in outcomes.items():
        matching = outcomes[p,o,'reported',c]
        primary = outcomes[p,'same' if o=='opposite' else o,k,c]
        yield dict(r,report_hit=matching['hit'],same_hit=primary['hit'],
                   report_quiet=matching['quiet'],same_quiet=primary['quiet'])


def collect(source,rates,joint,folder):
    plan,tasks,refs = design(source,rates,joint)
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed direction protocol')
    if any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
        raise ValueError('changed camera inputs')
    def check(spec,rows):
        validate(spec,rows,refs[identifier(spec)])
    for spec,rows in local_replay.collect(folder,tasks,check):
        yield from pair(spec,rows)


def aggregate(group):
    if len({(r['clip'],r['seed']) for r in group})!=len(group):
        raise ValueError('duplicate direction exposure')
    hits = [r for r in group if r['hit']]
    result = dict(windows=len(group),clips=len({r['clip'] for r in group}),
                  verified=sum(r['verified'] for r in group),
                  votes=sum(r['votes'] for r in group),settled_votes=sum(r['settled_votes'] for r in group),
                  no_votes=sum(not r['settled_votes'] for r in group),
                  early=sum(r['early'] for r in group),alerts=sum(r['first_s'] is not None for r in group),
                  confirmed=sum(r['confirmed'] for r in group),quiet_usable=sum(r['quiet'] for r in group),
                  paired=len(hits),paired_2s=sum(r['settled_s']<=2. for r in hits))
    quantiles(result,'median_error_mps',[r['error_p50'] for r in group if r['error_p50'] is not None])
    quantiles(result,'settled_s',[r['settled_s'] for r in hits])
    for prefix in ('report','same'):
        common = [r for r in group if r['quiet'] and r[prefix+'_quiet']]
        result[prefix+'_common'] = len(common)
        result[prefix+'_both'] = sum(r['hit'] and r[prefix+'_hit'] for r in common)
        result[prefix+'_gained'] = sum(r['hit'] and not r[prefix+'_hit'] for r in common)
        result[prefix+'_lost'] = sum(not r['hit'] and r[prefix+'_hit'] for r in common)
    return result


def summarize(data):
    panels = defaultdict(list)
    for r in data:
        for scope in ('all',r['weather'],r['phase'],r['actor']):
            panels[scope,r['position'],r['orientation'],r['case'],r['scale']].append(r)
    for (s,p,o,c,k),group in sorted(panels.items()):
        yield dict(scope=s,position=p,orientation=o,case=c,scale=k,**aggregate(group))


def publish(source,rates,joint,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(source,rates,joint,folder))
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
    for name in ('source','rates','joint','folder'):
        p.add_argument(name,type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.rates,args.joint,args.folder,args.publish)
