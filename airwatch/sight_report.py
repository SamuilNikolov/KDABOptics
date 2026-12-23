"""Summarize first sustained and fixed-time unassociated optical intervals."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,sight_trial
from .check_sight import audit,DETAIL
from .pass_protocol import fingerprint_file
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def measure(row):
    out = dict(stations=1,ready_packets=row['ready'],valid_packets=row['valid'],possible=row['possible'])
    stats = {}
    for key in ('first','fixed'):
        a = row[key]
        out[key] = int(a is not None)
        for name in ('present','optical','position','motion','valid','covered'):
            out[key+'_'+name] = bool(a and a[name])
        out[key+'_positive'] = bool(a and a['low']>0.)
        out[key+'_supported'] = bool(a and a['valid'] and a['low']>0.)
        out[key+'_multiple'] = bool(a and a['count']>1)
        if a and a['valid']:
            stats[key] = dict(low=a['low'],high=a['high'],width=a['high']-a['low'],
                              time=a['time'],target=a['target'])
    return out,stats


def panels(entries):
    totals = defaultdict(Counter)
    values = defaultdict(list)
    for spec,rows in entries:
        for rule,group in rows.items():
            for case,row in group.items():
                counts,stats = measure(row)
                scopes = ['all']
                if case in DETAIL:
                    scopes.extend(spec['clip'].rsplit('_',2))
                for scope in scopes:
                    key = scope,spec['profile'],case,rule
                    totals[key].update(counts)
                    for kind,x in stats.items():
                        values[key,kind].append(x)
    for key,counts in sorted(totals.items()):
        sc,p,c,r = key
        out = dict(scope=sc,profile=p,case=c,rule=r,**counts)
        for kind in ('first','fixed'):
            for k in ('low','high','width','time','target'):
                quantiles(out,kind+'_'+k,[v[k] for v in values[key,kind]])
        yield out


def publish(source,folder,out):
    plan,jobs = sight_trial.design(source)
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('different study or existing archive')
    if any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items()):
        raise ValueError('changed synthetic camera data')
    receipts = []
    def yield_data():
        for s,r in local_replay.collect(folder,jobs,sight_trial.validate):
            receipts.append(identifier([s,r]))
            yield s,r
    data = list(panels(yield_data()))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(receipts),jobs=len(receipts),
                   report=fingerprint_file(Path(__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.folder,a.publish)
