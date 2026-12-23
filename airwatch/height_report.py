"""Matched height decisions, vertical errors and empirical coverage under drift."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .height_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles

CONTROLS = dict(up10='quiet',up_clock='clock',up_east_drift='east_drift',
                up_lateral_drift='drift2')


def pair(spec,rows):
    index = {(r['case'],r['duration'],r['sigma'],r['arm']):r for r in rows}
    for (c,d,s,k),r in index.items():
        quiet = None
        if c in CONTROLS:
            base = index[CONTROLS[c],d,s,k]
            quiet = base['valid'] and not base['sign']
        yield dict(spec,**r,quiet=quiet)


def collect(source,folder):
    plan,tasks,refs = design(source)
    if read(folder/'plan.json')!=plan:
        raise ValueError('changed reference or height estimator')
    for spec,rows in local_replay.collect(folder,tasks,validate):
        ref = refs[identifier(spec)]
        baseline = {(r['case'],r['duration'],r['sigma']):r['status']=='conditional'
                    for r in ref['rows'] if r['bound']==plan['bound']}
        for row in pair(spec,rows):
            if row['vector']!=baseline.get((row['case'],row['duration'],row['sigma'])):
                raise ValueError('inconsistent reference full-vector status')
            yield row


def aggregate(data):
    valid = [r for r in data if r['valid']]
    target = [r for r in valid if r['expected_m'] is not None]
    signed = [r for r in target if r['sign']*r['expected_m']>0.]
    hits = [r for r in signed if r['quiet']]
    errors = [r['estimate_m']-r['expected_m'] for r in target]
    out = dict(windows=len(data),valid=len(valid),full=sum(r['vector'] is True for r in data),
               unbounded=sum(r['status']=='unbounded' for r in data),
               inconsistent=sum(r['status']=='inconsistent' for r in data),
               alerts=sum(bool(r['sign']) for r in valid),correct_sign=len(signed),
               quiet=sum(r['quiet'] is True for r in data),paired=len(hits),
               paired_without_vector=sum(r['vector'] is False for r in hits),
               covered=sum(r['low_m']<=r['expected_m']<=r['high_m'] for r in target),
               within_2m=sum(abs(v)<=2. for v in errors),within_5m=sum(abs(v)<=5. for v in errors),
               paired_within_2m=sum(abs(r['estimate_m']-r['expected_m'])<=2. for r in hits))
    for mode in ('constant','horizontal','linear','lateral'):
        out[mode] = sum(r['mode']==mode for r in data)
    quantiles(out,'width_m',[r['high_m']-r['low_m'] for r in valid])
    quantiles(out,'signed_error_m',errors)
    quantiles(out,'error_m',[abs(v) for v in errors])
    quantiles(out,'hit_error_m',[abs(r['estimate_m']-r['expected_m']) for r in hits])
    return out


def summarize(data):
    panels = defaultdict(list)
    for r in data:
        for scope in ('all',r['phase']):
            panels[scope,r['sigma'],r['duration'],r['case'],r['arm']].append(r)
    for (scope,sigma,duration,case,arm),group in sorted(panels.items()):
        if len({(r['phase'],r['actor'],r['seed']) for r in group})!=len(group):
            raise ValueError('duplicate height station')
        yield dict(scope=scope,sigma=sigma,duration=duration,case=case,arm=arm,**aggregate(group))


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(source,folder))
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
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.folder,args.publish)
