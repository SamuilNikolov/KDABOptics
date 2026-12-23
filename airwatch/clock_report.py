"""Contrast synchronized and clock-ambiguous fits without dropping uninformative windows."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .clock_campaign import protocol,schedule,validate
from .clock_trial import settings
from .recordings import MODELS,read
from .phase_inputs import PHASES
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def paired(spec,obj):
    lookup = {(r['case'],r['duration'],r['sigma'],r['bound']):r for r in obj['rows']}
    for r in obj['rows']:
        d,s,b = r['duration'],r['sigma'],r['bound']
        fixed = lookup[r['case'],d,s,0.]
        control = lookup['quiet',d,s,b]
        yield dict(spec,**r,baseline=fixed['position'],quiet=control['status']!='inconsistent'
                   and not control['position'])


def collect(folder,partial=False):
    plan = read(folder/'plan.json')
    if plan!=protocol(plan['repeats']):
        raise ValueError('different implementation or design')
    data = []
    for spec,obj in local_replay.collect(folder,schedule(plan),validate,partial):
        data.extend(paired(spec,obj))
    return data


def aggregate(group):
    if len({(r['actor'],r['phase'],r['seed']) for r in group})!=len(group):
        raise ValueError('duplicate comparison')
    valid = [r for r in group if r['status']!='inconsistent']
    excludes = [r for r in valid if r['excludes_zero']]
    error = [r for r in valid if r['error_m'] is not None]
    bound = group[0]['bound']
    out = dict(windows=len(group),quiet=sum(r['quiet'] for r in group),
               inconsistent=len(group)-len(valid),conditional=sum(r['status']=='conditional' for r in valid),
               alerts=sum(r['position'] for r in valid),paired=sum(r['position'] and r['quiet'] for r in valid),
               gained=sum(r['position'] and not r['baseline'] for r in group),
               lost=sum(not r['position'] and r['baseline'] for r in group),
               excludes_zero=len(excludes),correct_sign=sum(r['best_s']*r['shift_s']>0. for r in excludes),
               covers=sum(r['low_s']<=r['shift_s']<=r['high_s'] for r in valid),
               full_domain=sum(r['low_s']==-bound and r['high_s']==bound for r in valid),
               within_5m=sum(r['error_m']<=5. for r in error))
    quantiles(out,'width_s',[r['high_s']-r['low_s'] for r in valid])
    quantiles(out,'best_error_s',[abs(r['best_s']-r['shift_s']) for r in valid])
    quantiles(out,'clock_only_error_s',[abs(r['clock_only_s']-r['shift_s']) for r in valid])
    quantiles(out,'error_m',[r['error_m'] for r in error])
    quantiles(out,'up_error_m',[r['up_error_m'] for r in error])
    return out


def summarize(data,by_phase=False):
    groups = defaultdict(list)
    for r in data:
        scope = r['phase'] if by_phase else 'all'
        groups[scope,r['sigma'],r['case'],r['duration'],r['bound']].append(r)
    for (scope,sigma,case,duration,bound),group in sorted(groups.items()):
        yield dict(scope=scope,sigma=sigma,case=case,duration=duration,bound=bound,**aggregate(group))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        tables = {}
        for name,by_phase in (('summary.csv',False),('phase.csv',True)):
            path = dest/name
            table(path,list(summarize(data,by_phase)))
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            tables[name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),lf_tables=tables))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.folder,args.publish)
    else:
        data = collect(args.folder,True)
        n = len(data)//(len(PHASES)*len(MODELS)*len(list(settings())))
        print('Complete repeats',n)
        for r in summarize([r for r in data if r['seed']<n]):
            if r['sigma']==3 and r['bound']:
                print(*(r[k] for k in ('case','duration','windows','paired','conditional',
                                       'excludes_zero','covers','width_s_p50')))
