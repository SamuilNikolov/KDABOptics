"""Compare velocity outcomes before and after perturbing the position channel."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,rate_report
from .joint_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    index = {(r['position'],r['case'],r['scale']):r for r in rows}
    for r in rows:
        p,c,s = r['position'],r['case'],r['scale']
        yield dict(spec,**r,weather=weather,phase=phase,actor=actor,
                   control=index[p,'nominal',s],baseline=index['noisy',c,s],
                   original=index['noisy','nominal',s])


def collect(source,reference,folder,partial=False):
    plan,tasks,controls = design(source,reference)
    if read(folder/'plan.json')!=plan:
        raise ValueError('changed joint design or baseline')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('changed optical record')
    def check(spec,rows):
        validate(spec,rows,controls)
    data = []
    for spec,rows in local_replay.collect(folder,tasks,check,partial):
        data.extend(pair(spec,rows))
    return data


def silent(control):
    return bool(control['settled_votes'] and not control['early'] and control['first_s'] is None)


def aggregate(group):
    if len({(r['clip'],r['seed']) for r in group})!=len(group):
        raise ValueError('duplicate replay')
    out = rate_report.aggregate(group,True)
    # Confirmed responses before and after perturbing position, regardless
    # of whether a nominal velocity trial also responded on the new geometry.
    hits = rate_report.detected
    common = [r for r in group if r['settled_votes'] and r['baseline']['settled_votes']]
    aligned = [r for r in common if silent(r['control']) and silent(r['original'])]
    original_quiet = [r for r in group if silent(r['original'])]
    errors = [r['error_p50']-r['baseline']['error_p50'] for r in group
              if r['verified'] and r['baseline']['verified']]
    out.update(common_votes=len(common),shared_quiet=len(aligned),
               lost_support=sum(bool(r['baseline']['settled_votes']) and not r['settled_votes'] for r in group),
               gained_support=sum(not r['baseline']['settled_votes'] and bool(r['settled_votes']) for r in group),
               original_quiet=len(original_quiet),
               confirmed_on_original_quiet=sum(hits(r) for r in original_quiet),
               both=sum(hits(r) and hits(r['baseline']) for r in group),
               gained=sum(hits(r) and not hits(r['baseline']) for r in group),
               lost=sum(not hits(r) and hits(r['baseline']) for r in group),
               shared_both=sum(hits(r) and hits(r['baseline']) for r in aligned),
               shared_gained=sum(hits(r) and not hits(r['baseline']) for r in aligned),
               shared_lost=sum(not hits(r) and hits(r['baseline']) for r in aligned))
    quantiles(out,'error_delta_mps',errors)
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor'],r['weather'],r['phase']):
            groups[scope,r['position'],r['case'],r['scale']].append(r)
    for (scope,p,c,s),group in sorted(groups.items()):
        yield dict(scope=scope,position=p,case=c,scale=s,**aggregate(group))


def publish(source,reference,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source,reference,folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),
                   aggregator=digest(Path(rate_report.__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('reference',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.source,args.reference,args.folder,args.publish)
    else:
        data = collect(args.source,args.reference,args.folder,True)
        n = len({(r['clip'],r['seed']) for r in data})//24
        print('Complete repeats',n)
        keys = ('position','case','scale','windows','no_votes','confirmed','quiet_usable','paired',
                'shared_quiet','shared_lost','median_error_mps_p50')
        print(*keys)
        for r in summarize([x for x in data if x['seed']<n]):
            if r['scope']=='all' and r['case'] in ('nominal','side2'):
                print(*(r.get(k,'-') for k in keys))
