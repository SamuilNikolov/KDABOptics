"""Score the first causal range change separately from an oracle-timed diagnostic."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .range_campaign import protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def paired(spec,arm,rows):
    controls = {}
    for r in rows:
        key = r['half'],r['method'],r['rule']
        if r['case']=='noisy':
            controls[key] = r
        c = controls[key]
        quiet = not c['early'] and c['delay_s'] is None
        common = c['known_m'] is not None and r['known_m'] is not None
        paired = bool(quiet and common and r['verified'] and r['onset_error_s']==0.)
        yield dict(spec,actor=arm['actor'],phase=arm['phase'],coat=arm['coat'],width=arm['width'],
                   analyzer=arm['method'],quiet=quiet,common=common,paired=paired,**r)


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    if protocol(source,plan['repeats'])!=plan:
        raise ValueError('changed range protocol')
    if any(digest(source/(k+'.json'))!=h for k,h in plan['clips'].items()):
        raise ValueError('optical archive changed')
    out = []
    for spec,rows in local_replay.collect(folder,schedule(plan),validate,partial):
        out.extend(paired(spec,plan['arms'][spec['clip']],rows))
    return out


def aggregate(rows):
    out = dict(windows=len(rows),trajectories=len({(r['actor'],r['phase']) for r in rows}),
               views=len({r['clip'] for r in rows}),
               early=sum(r['early'] for r in rows),alerts=sum(r['delay_s'] is not None for r in rows),
               verified=sum(r['verified'] for r in rows),unavailable=sum(not r['available'] for r in rows),
               quiet=sum(r['quiet'] for r in rows),common=sum(r['common'] for r in rows),
               known_alerts=sum(r['known_alert'] for r in rows),
               unstable=sum(r['known_status']=='unstable_type' for r in rows),
               localized=sum(r['verified'] and r['onset_error_s']==0. for r in rows))
    if rows[0]['case'] in ('noisy','side25') or rows[0]['expected_m']:
        quantiles(out,'known_error_m',[abs(r['known_m']-r['expected_m']) for r in rows if r['known_m'] is not None])
    else:
        quantiles(out,'known_error_m',[])
    out['known'] = sum(r['known_m'] is not None for r in rows)
    if rows[0]['expected_m']:
        hits = [r for r in rows if r['paired']]
        out.update(paired=len(hits),correct_sign=sum(r['change_m']*r['expected_m']>0 for r in hits),
                   within_quarter=sum(abs(r['change_m']-r['expected_m'])<=.25*abs(r['expected_m']) for r in hits))
        quantiles(out,'first_error_m',[abs(r['change_m']-r['expected_m']) for r in hits])
        quantiles(out,'delay_s',[r['delay_s'] for r in hits])
        quantiles(out,'peak_error_m',[abs(r['peak_m']-r['expected_m']) for r in hits if r['peak_m'] is not None])
    return out


def summarize(data):
    panels = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor'],r['phase']):
            panels[scope,r['width'],r['analyzer'],r['half'],r['method'],r['rule'],r['case']].append(r)
    for (scope,width,analyzer,n,method,rule,case),group in sorted(panels.items()):
        yield dict(scope=scope,width=width,analyzer=analyzer,half=n,method=method,rule=rule,case=case,
                   **aggregate(group))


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
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.folder,args.publish)
