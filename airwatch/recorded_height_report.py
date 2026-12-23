"""Report height resolution conditional on verified optical support and over all trials."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .height_recorded import CONTROLS
from .recorded_height_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    lookup = {(r['case'],r['duration'],r['arm']):r for r in rows}
    for (c,d,k),r in lookup.items():
        quiet = False
        if c in CONTROLS:
            ref = lookup[CONTROLS[c],d,k]
            quiet = ref['link']=='verified' and ref['valid'] and not ref['sign']
        yield dict(spec,weather=weather,phase=phase,actor=actor,**r,quiet=quiet)


def collect(source,baseline,folder):
    plan,tasks,refs = design(source,baseline)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different endpoint or implementation')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('changed optical input')
    def check(s,rows):
        validate(s,rows,refs[identifier(s)])
    for spec,rows in local_replay.collect(folder,tasks,check):
        yield from pair(spec,rows)


def aggregate(group):
    verified = [r for r in group if r['link']=='verified']
    usable = [r for r in verified if r['valid']]
    target = [r for r in usable if r['expected_m'] is not None]
    signed = [r for r in target if r['sign']*r['expected_m']>0.]
    hits = [r for r in signed if r['quiet']]
    errors = [r['estimate_m']-r['expected_m'] for r in target]
    out = dict(windows=len(group),clips=len({r['clip'] for r in group}),verified=len(verified),
               valid=len(usable),wrong=sum(r['link']=='wrong' for r in group),
               unknown=sum(r['link']=='unknown' for r in group),
               unavailable=sum(r['link']=='unavailable' for r in group),
               inconsistent=sum(r['status']=='inconsistent' for r in verified),
               unbounded=sum(r['status']=='unbounded' for r in verified),
               raw=sum(bool(r['sign']) for r in group),confirmed=sum(bool(r['sign']) for r in usable),
               signed=len(signed),quiet=sum(r['quiet'] for r in group),paired=len(hits),
               common=sum(r['quiet'] for r in usable),
               covered=sum(r['low_m']<=r['expected_m']<=r['high_m'] for r in target),
               within_2m=sum(abs(v)<=2. for v in errors),within_5m=sum(abs(v)<=5. for v in errors),
               paired_within_2m=sum(abs(r['estimate_m']-r['expected_m'])<=2. for r in hits))
    for mode in ('constant','horizontal','linear','lateral'):
        out[mode] = sum(r['mode']==mode for r in usable)
    quantiles(out,'width_m',[r['high_m']-r['low_m'] for r in usable])
    quantiles(out,'signed_error_m',errors)
    quantiles(out,'error_m',[abs(v) for v in errors])
    quantiles(out,'hit_error_m',[abs(r['estimate_m']-r['expected_m']) for r in hits])
    return out


def summarize(data):
    panels = defaultdict(list)
    for r in data:
        for scope in ('all',r['weather'],r['phase'],r['actor']):
            panels[scope,r['case'],r['duration'],r['arm']].append(r)
    for (scope,c,d,k),group in sorted(panels.items()):
        if len({(r['clip'],r['seed']) for r in group})!=len(group):
            raise ValueError('repeated image and draw')
        yield dict(scope=scope,case=c,duration=d,arm=k,**aggregate(group))


def publish(source,baseline,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(source,baseline,folder))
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
    p.add_argument('baseline',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.baseline,args.folder,args.publish)
