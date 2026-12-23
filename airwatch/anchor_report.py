"""Audit first optical discrepancies against retained anchors under four visibility conditions."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .anchor_campaign import design, validate
from .anchor_trial import LIMITS
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .step_report import quantiles

MEASURES = ('t','age_s','continuous_s','estimate_m','current_m','lower_m',
            'error_m','current_error_m','target_m')


def pair(rows):
    controls = {a['method']:a for a in rows if a['case']=='noisy'}
    for r in rows:
        a = r['first']
        b = controls[r['method']]
        quiet = b['verified']>0 and not b['early'] and b['first'] is None
        paired = bool(quiet and a and a['verified'])
        signed = bool(paired and a['signed'] and a['bridge']=='verified')
        yield dict(r,quiet=quiet,paired=paired,signed=signed)


def summary(group):
    first = [r['first'] for r in group if r['first']]
    hits = [r['first'] for r in group if r['signed']]
    out = dict(windows=len(group),eligible=sum(r['verified']>0 for r in group),
               prehistory=sum(r['pre']>0 for r in group),
               seen=sum(r['seen'] for r in group),unique=sum(r['unique'] for r in group),
               verified=sum(r['verified'] for r in group),early=sum(r['early'] for r in group),
               quiet=sum(r['quiet'] for r in group),raw=len(first),
               confirmed=sum(r['verified'] for r in first),
               wrong=sum(r['bridge']=='wrong' for r in first),
               unknown=sum(r['bridge']=='unknown' for r in first),
               checked=sum(r['bridge']=='verified' for r in first),
               paired=sum(r['paired'] for r in group),signed=len(hits),
               signed_2s=sum(a['t']<=2. for a in hits),signed_5s=sum(a['t']<=5. for a in hits),
               before=sum(a['pre_anchor'] for a in hits),history=sum(a['only_history'] for a in hits),
               current_votes=sum(a['unique_votes']==2 for a in hits),
               with_anchor=sum(a['age_s'] is not None for a in hits),
               consecutive=sum(a['continuous_s'] is not None for a in hits),
               instant_5m=sum(a['current_error_m']<=5. for a in hits),
               rolling_5m=sum(a['error_m']<=5. for a in hits))
    for key in MEASURES:
        quantiles(out,key,[r[key] for r in hits if r[key] is not None])
    return out


def budgets(group):
    for key in ('age_s','continuous_s'):
        for limit in LIMITS:
            kept = [r for r in group if r['first'] and r['first'][key] is not None
                    and r['first'][key]<=limit]
            yield dict(clock=key,limit_s=limit,windows=len(group),raw=len(kept),
                       wrong=sum(r['first']['bridge']=='wrong' for r in kept),
                       unknown=sum(r['first']['bridge']=='unknown' for r in kept),
                       checked=sum(r['first']['bridge']=='verified' for r in kept),
                       signed=sum(r['signed'] for r in kept),
                       signed_2s=sum(r['signed'] and r['first']['t']<=2. for r in kept))


def panels(blocks):
    groups = defaultdict(list)
    for spec,rows in blocks:
        for a in pair(rows):
            for scope in ('all',*spec['clip'].rsplit('_',2)):
                groups[scope,spec['profile'],a['case'],a['method']].append(a)
    for (s,p,c,m),group in sorted(groups.items()):
        key = dict(scope=s,profile=p,case=c,method=m)
        yield dict(key,**summary(group)),[dict(key,**a) for a in budgets(group)] if s=='all' else []


def publish(root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks,refs = design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed anchor protocol')
    data = list(local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs)))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        stats,limits = zip(*panels(data))
        table(dest/'summary.csv',list(stats))
        table(dest/'budgets.csv',[a for block in limits for a in block])
        hashes = {}
        for path in sorted(dest.glob('*.csv')):
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,results=identifier(data),
                   windows=sum(len(r) for _,r in data),report=digest(Path(__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
