"""Measure velocity alert coverage, signed discrepancy errors and paired control responses."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .rate_campaign import protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(spec,rows):
    weather,phase,actor = spec['clip'].rsplit('_',2)
    controls = {}
    for r in rows:
        key = r['window_s'],r['scale'],r['threshold_mps']
        if r['case']=='nominal':
            controls[key] = r
        yield dict(spec,**r,weather=weather,phase=phase,actor=actor,control=controls[key])


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    if dict(protocol(source,plan['repeats'],False),code=plan['code'])!=plan:
        raise ValueError('changed velocity study')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('changed source clip')
    out = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate,partial):
        out.extend(pair(spec,rows))
    return out


def quiet(r):
    c = r['control']
    return not c['early'] and c['first_s'] is None


def detected(r):
    """Require verified first response and verified first all-post vote, without retries."""
    return r['verified_s'] is not None and r['settled_s'] is not None


def aggregate(rows,details):
    case = rows[0]['case']
    totals = {k:sum(r[k] for r in rows) for k in ('opportunities','verified','unverified','withheld',
              'late','votes','settled_votes','early','pending_early','first_unverified','settled_unverified')}
    out = dict(windows=len(rows),clips=len({r['clip'] for r in rows}),**totals,
               no_estimate=sum(not r['verified'] for r in rows),
               no_votes=sum(not r['settled_votes'] for r in rows),
               alerts=sum(r['first_s'] is not None for r in rows),
               verified_first=sum(r['verified_s'] is not None for r in rows),
               confirmed=sum(detected(r) for r in rows))
    # Do not reclassify a silent but unusable comparison as a true negative.
    controls = [r for r in rows if quiet(r) and r['settled_votes']]
    out['quiet_usable'] = len(controls)
    estimates = [r for r in rows if r['verified']]
    quantiles(out,'median_error_mps',[r['error_p50'] for r in estimates])
    quantiles(out,'expected_mps',[r['expected_p50'] for r in estimates])
    if details:
        quantiles(out,'tail_error_mps',[r['error_p95'] for r in estimates])
        quantiles(out,'lag_s',[r['lag_p50'] for r in estimates])
    if case!='nominal':
        positive = [r for r in controls if detected(r)]
        out.update(paired=len(positive),paired_1mps=sum(r['error_p50']<=1. for r in positive))
        quantiles(out,'first_s',[r['first_s'] for r in positive])
        quantiles(out,'settled_s',[r['settled_s'] for r in positive])
        if case.startswith(('side','climb')):
            key = 'right_mps' if case.startswith('side') else 'up_mps'
            # Orient by injection sign for reporting only. Do not change detector scores.
            signed = [r[key]*(-1)**r['seed'] for r in estimates]
            out.update(correct_sign=sum(v>0 for v in signed))
            quantiles(out,'signed_mps',signed)
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        scopes = ('all',)
        if r['noise'] and r['threshold_mps']==2. and r['window_s']==1.:
            scopes += (r['actor'],r['weather'],r['phase'])
        for scope in scopes:
            groups[scope,r['noise'],r['window_s'],r['scale'],r['threshold_mps'],r['case']].append(r)
    for (scope,noise,w,s,t,c),group in sorted(groups.items()):
        yield dict(scope=scope,noise=noise,window_s=w,scale=s,threshold_mps=t,case=c,
                   **aggregate(group,scope=='all'))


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
        n = len({(r['clip'],r['seed']) for r in data if r['noise']})//24
        print('Complete noisy repeats',n)
        print('window_s scale case windows no_votes alerts quiet_usable paired median_error_mps')
        for r in summarize([v for v in data if v['noise'] and v['seed']<n]):
            if r['scope']=='all' and r['threshold_mps']==2. and r['case'] in ('nominal','side5','climb5'):
                print(*(r.get(k,'-') for k in ('window_s','scale','case','windows','no_votes','alerts',
                                               'quiet_usable','paired','median_error_mps_p50')))
