"""Measure optical false episodes per hour and exposure lost to calibration."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from flight import Fleet
from . import local_replay
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .startup_campaign import protocol,schedule,validate

COUNTS = ('seconds','packets','opportunities','measured','cold','roughness','ready','active',
          'episodes','clusters','cold_starts','roughness_starts','ready_starts')


def collect(folder):
    plan = read(folder/'plan.json')
    if protocol(Fleet(),plan['repeats'])!=plan:
        raise ValueError('different optical calibration study')
    for s,rows in local_replay.collect(folder,schedule(plan),lambda s,r:validate(s,r,plan['periods'])):
        base = {r['policy']:r for r in rows}
        for r in rows:
            yield dict(s,**r,seconds=plan['periods'][s['actor']],
                       nominal=base['nominal']['episodes'],strict=base['minimum']['episodes'])


def aggregate(group):
    n = len(group)
    if len({(r['actor'],r['seed']) for r in group})!=n:
        raise ValueError('duplicate circuit')
    a = {k:sum(r[k] for r in group) for k in COUNTS}
    hours = a['seconds']/3600.
    total = dict(runs=n,**a,any_response=sum(r['episodes']>0 for r in group),
                 episodes_per_hour=round(a['episodes']/hours,6),
                 clusters_per_hour=round(a['clusters']/hours,6),
                 measured_fraction=round(a['measured']/a['packets'],7),
                 active_fraction=round(a['active']/a['measured'],7))
    for name in ('nominal','strict'):
        total[name+'_fewer'] = sum(r['episodes']<r[name] for r in group)
        total[name+'_more'] = sum(r['episodes']>r[name] for r in group)
        total[name+'_delta'] = sum(r['episodes']-r[name] for r in group)
    return total


def summarize(data):
    panels = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor']):
            panels[scope,r['condition'],r['policy']].append(r)
    for (scope,c,p),group in sorted(panels.items()):
        yield dict(scope=scope,condition=c,policy=p,**aggregate(group))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = list(collect(folder))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        paths = [dest/'circuits.csv',dest/'summary.csv']
        table(paths[0],data)
        table(paths[1],list(summarize(data)))
        for path in paths:
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   runs=len(data),report=digest(Path(__file__)),lf_tables={p.name:digest(p) for p in paths}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.folder,args.publish)
