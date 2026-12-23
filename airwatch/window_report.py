"""Audit first time-window measurements, using the exact matched single-frame comparator."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import window_camera as study,sight_trial,local_replay
from .check_archive import METRICS,read,verify_files
from .check_window import audit,DETAIL,PAIRED
from .pass_protocol import fingerprint_file
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def matched(data,previous):
    """Exclude the earlier final packet, which cannot wait for the later camera samples."""
    for tolerance,name in [('12','clock'),('24','wide')]:
        for c,r in previous[name].items():
            same = data['single'][tolerance][c]
            for k in ('first','fixed'):
                a,b = r[k],same[k]
                if a and a['packet']==44:
                    a = None
                if ((a is None)!=(b is None) or a and (
                        a['packet']!=b['index'] or abs(a['low']-b['lower'])>1.e-6
                        or abs(a['time']-b['time'])>1.e-6 or a['valid']!=b['valid'])):
                    raise ValueError(f'single-frame result differs for {c} {tolerance} {k}')


def score(r):
    first,fixed = r['first'],r['fixed']
    supported = bool(first and first['valid'])
    positive = bool(fixed and fixed['lower']>0.)
    out = dict(stations=1,ready_packets=r['ready'],valid_packets=r['valid'],possible=r['possible'],
               raw=first is not None,supported=supported,prompt=supported and first['time']<=2.,
               sensor_failed=bool(first and not first['sensor']),
               geometry_failed=bool(first and not first['geometry']),
               fixed=fixed is not None,fixed_valid=bool(fixed and fixed['valid']),
               fixed_positive=positive,fixed_supported=positive and fixed['valid'])
    stats = {}
    for k,x in [('first',first),('fixed',fixed)]:
        if x and x['valid']:
            stats[k] = dict(time=x['time'],lower=x['lower'],target=x['target'],
                            slack=max(0.,x['target']-x['lower']))
    return out,stats


def panels(entries):
    totals = defaultdict(Counter)
    stats = defaultdict(list)
    for s,data in entries:
        for b in map(str,study.model.NOISE):
            for c in study.CASES:
                ref,_ = score(data['single'][b][c])
                for name in study.model.METHODS:
                    counts,observed = score(data[name][b][c])
                    for k in PAIRED:
                        counts[k+'_gained'] = counts[k] and not ref[k]
                        counts[k+'_lost'] = ref[k] and not counts[k]
                    scopes = ('all',*s['clip'].rsplit('_',2)) if c in DETAIL else ('all',)
                    for scope in scopes:
                        key = scope,s['profile'],c,int(b),name
                        totals[key].update(counts)
                        for tag,x in observed.items():
                            stats[key,tag].append(x)
    for key,counts in sorted(totals.items()):
        sc,p,c,b,name = key
        out = dict(scope=sc,profile=p,case=c,tolerance_m=b,method=name,**counts)
        for tag in ('first','fixed'):
            for k in ('time','lower','target','slack'):
                quantiles(out,tag+'_'+k,[x[k] for x in stats[key,tag]])
        yield out


def publish(root,out):
    source,folder,earlier = root/'Cadence836',root/'Window908',root/'Sight906'
    plan,jobs = study.design(source)
    baseline,prev = sight_trial.design(source)
    ref = METRICS/'sight_906'
    verify_files(ref)
    saved = read(ref/'manifest.json')
    if (out.exists() or plan!=read(folder/'plan.json') or baseline!=read(earlier/'plan.json')
            or saved['plan']!=baseline or prev!=jobs):
        raise ValueError('different camera input or existing archive')
    if any(digest(source/(c+'.json'))!=v for c,v in plan['clips'].items()):
        raise ValueError('changed camera tracks')
    current,prior = [],[]
    def entries():
        a = local_replay.collect(folder,jobs,study.validate)
        b = local_replay.collect(earlier,jobs,sight_trial.validate)
        for (s,r),(x,y) in zip(a,b,strict=True):
            if s!=x:
                raise ValueError('different paired jobs')
            matched(r,y)
            current.append(identifier([s,r]))
            prior.append(identifier([x,y]))
            yield s,r
    data = list(panels(entries()))
    if identifier(prior)!=saved['rows']:
        raise ValueError('changed Sight906 receipts')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        file = dest/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(current),jobs=len(current),
                    reference=saved['rows'],report=fingerprint_file(Path(__file__)),lf_tables={file.name:digest(file)}))
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.publish)
