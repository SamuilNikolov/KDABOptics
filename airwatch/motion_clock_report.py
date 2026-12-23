"""Summarize timing signs, abstentions and changes against constant-displacement fits."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .motion_clock_campaign import CONTROL,design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def sign(r):
    if not r['valid']:
        return 0
    return int(r['low_s']>0.)-int(r['high_s']<0.)


def comparisons(rows):
    index = {(r['case'],r['duration'],r['sigma'],r['method']):r for r in rows}
    for (c,d,s,k),r in index.items():
        same = index[c,d,s,'constant']
        base = index[CONTROL[c],d,s,k] if c in CONTROL else None
        quiet = base is not None and base['valid'] and not sign(base)
        yield dict(r,quiet=quiet,direction=sign(r),reference=sign(same),
                   paired=quiet and sign(r)*r['shift_s']>0.)


def aggregate(group):
    valid = [r for r in group if r['valid']]
    signs = [r for r in valid if r['direction']]
    output = dict(windows=len(group),valid=len(valid),excluded=len(signs),
                  covered=sum(r['low_s']<=r['shift_s']<=r['high_s'] for r in valid),
                  full=sum(r['low_s']==-.25 and r['high_s']==.25 for r in valid),
                  signed=sum(r['direction']*r['shift_s']>0. for r in signs),
                  reversed=sum(r['direction']*r['shift_s']<0. for r in signs),
                  false_sign=sum(not r['shift_s'] for r in signs),
                  quiet=sum(r['quiet'] for r in group),paired=sum(r['paired'] for r in group),
                  released_only=sum(not r['reference'] for r in signs),
                  constant_only=sum(bool(r['reference']) and not r['direction'] for r in group),
                  opposite=sum(r['reference']*r['direction']<0 for r in signs))
    quantiles(output,'width_ms',[1000*(r['high_s']-r['low_s']) for r in valid])
    quantiles(output,'best_error_ms',[1000*abs(r['best_s']-r['shift_s'])
                                     for r in valid if r['best_s'] is not None])
    return output


def summary(data):
    groups = defaultdict(list)
    for spec,rows in data:
        for a in comparisons(rows):
            scopes = ['all']
            if a['sigma']==3. and a['duration']==90 and a['method'] in ('constant','envelope'):
                scopes += [spec['phase'],spec['actor']]
            for scope in scopes:
                groups[scope,a['case'],a['sigma'],a['duration'],a['method']].append(a)
    for (scope,c,s,d,k),group in sorted(groups.items()):
        yield dict(scope=scope,case=c,sigma=s,duration=d,method=k,**aggregate(group))


def publish(root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks,refs = design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed experiment')
    data = list(local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs)))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summary(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(data),
                   comparisons=sum(len(r) for _,r in data),report=digest(Path(__file__)),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
