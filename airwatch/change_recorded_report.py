"""Summarize first optical change measurements and verified follow-ups in synthetic clips."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .change_recorded_campaign import POLICIES,design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def pair(data):
    controls = {a['method']:a for a in data if a['case']=='noisy'}
    for r in data:
        b = controls[r['method']]
        a = r['first']
        quiet = b['verified']>0 and not b['early'] and b['first'] is None
        ok = bool(quiet and a and a['bridge']=='verified' and a['verified'] and a['signed'])
        yield dict(r,quiet=quiet,signed=ok)


def summarize(data):
    first = [r['first'] for r in data if r['first']]
    hit = [r['first'] for r in data if r['signed']]
    complete = [a for a in hit if a['follow'] and a['follow']['label']=='verified']
    attached = [a['fit'] for a in hit if a['fit']]
    fits = [] if data[0]['case']=='drift2' else attached
    count = lambda rows,k:sum(r[k]<=5. for r in rows)
    stats = dict(windows=len(data),eligible=sum(r['verified']>0 for r in data),
                 quiet=sum(r['quiet'] for r in data),early=sum(r['early'] for r in data),
                 raw=len(first),wrong=sum(a['bridge']=='wrong' for a in first),
                 unknown=sum(a['bridge']=='unknown' for a in first),
                 checked=sum(a['bridge']=='verified' for a in first),
                 raw_change=sum(bool(a['fit']) for a in first),
                 signed=len(hit),by_2s=sum(a['t']<=2. for a in hit),
                 attached=len(attached),fits=len(fits),exact=sum(f['exact'] for f in fits),
                 jump_5m=count(fits,'jump_error'),optical_5m=count(fits,'optical_error'),
                 mean_5m=count(fits,'mean_error'),followed=len(complete),
                 initial_5m=count(complete,'current_error'),
                 follow_5m=sum(a['follow']['error']<=5. for a in complete))
    for k in ('t','age_s','current_error','rolling_error'):
        quantiles(stats,k,[a[k] for a in hit if a[k] is not None])
    for k in ('jump_error','optical_error','mean_error','unique'):
        quantiles(stats,k,[f[k] for f in fits])
    quantiles(stats,'initial_matched',[a['current_error'] for a in complete])
    quantiles(stats,'follow_error',[a['follow']['error'] for a in complete])
    return stats


def panels(blocks):
    groups = defaultdict(list)
    for spec,rows in blocks:
        for row in pair(rows):
            # Keep the full four-profile table and weather/phase/aircraft
            # breakdowns for the unmodified camera observations.
            scopes = ['all']
            if spec['profile']=='continuous':
                scopes.extend(spec['clip'].rsplit('_',2))
            for scope in scopes:
                groups[scope,spec['profile'],row['case'],row['method']].append(row)
    for (s,p,c,m),g in sorted(groups.items()):
        yield dict(scope=s,profile=p,case=c,method=m,**summarize(g))


def publish(root,folder,out):
    plan,tasks,refs = design(root)
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('existing archive or changed study')
    hashes = {}
    def blocks():
        for s,r in local_replay.collect(folder,tasks,lambda k,v:validate(k,v,refs)):
            hashes[identifier(s)] = identifier(r)
            yield s,r
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        stats = list(panels(blocks()))
        table(path,stats)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,results=identifier(hashes),
                   comparisons=sum(r['windows'] for r in stats if r['scope']=='all'),
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
