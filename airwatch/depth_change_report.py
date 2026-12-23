"""Summarize paired depth changes and assumption failures on synthetic recordings."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .depth_change import BOUNDS, FRACTIONS, METHODS, interval
from .depth_change_campaign import NAMES, design, validate
from .depth_change_trial import CASES, CONTROLS
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .step_report import quantiles


def target(case,method):
    early,late = CASES[case][:2]
    return late if method=='absolute' else late-early


def control(case,method):
    if case=='anchored150' and method=='absolute':
        return None
    if case=='constant150' and method=='absolute':
        return 'noisy'
    return CONTROLS.get(case)


def measurements(spec,rows,method,b,f):
    index = {}
    for r in rows:
        c = r['case']
        expected = target(c,method)*(-1)**spec['seed']
        a = dict(valid=r['link']=='verified',link=r['link'],sign=0,target=expected)
        if r['link']!='unavailable':
            m = r['result']['estimates'][method]
            result = interval(m,f,b)
            a['sign'] = result['sign']
            if a['valid']:
                optical = r['reference'][method]
                error = m['estimate_m']-expected
                a.update(error_m=abs(error),bias_m=error,width_m=result['high_m']-result['low_m'],
                         effective_fraction=abs(optical)/m['scale_m'],
                         covered=result['low_m']<=expected<=result['high_m'],
                         inside=abs(optical)<=f*m['scale_m'])
        index[c] = a
    for c,a in index.items():
        counterpart = index.get(control(c,method))
        quiet = bool(counterpart and counterpart['valid'] and not counterpart['sign'])
        yield dict(a,case=c,quiet=quiet,paired=quiet and a['valid'] and a['sign']*a['target']>0)


def summarize(group):
    valid = [a for a in group if a['valid']]
    yes = [a for a in valid if a['sign']]
    hits = [a for a in yes if a['paired']]
    out = dict(windows=len(group),valid=len(valid),raw=sum(bool(a['sign']) for a in group),
               confirmed=len(yes),false_sign=sum(a['target']==0 for a in yes),
               correct=sum(a['target']*a['sign']>0 for a in yes),
               reversed=sum(a['target']*a['sign']<0 for a in yes),
               quiet=sum(a['quiet'] for a in group),common=sum(a['quiet'] for a in valid),
               paired=len(hits),paired_within_25m=sum(a['error_m']<=25. for a in hits),
               covered=sum(a['covered'] for a in valid),inside=sum(a['inside'] for a in valid),
               paired_inside=sum(a['inside'] for a in hits),
               missed_inside=sum(a['inside'] and not a['covered'] for a in valid))
    for link in ('unavailable','unknown','wrong'):
        out[link] = sum(r['link']==link for r in group)
    for label in ('error_m','bias_m','width_m','effective_fraction'):
        quantiles(out,label,[a[label] for a in valid])
    return out


def summary(plan,data):
    for m,b,f in product(METHODS,BOUNDS,FRACTIONS):
        panels = defaultdict(list)
        for spec,rows in data:
            name = spec['clip']
            if plan['source']=='cadence':
                scopes = ('all',*name.rsplit('_',2))
            else:
                arm = plan['arms'][name]
                key = str(arm['width'])+'_'+arm['method']
                scopes = ('all',key,key+'_'+arm['phase'],key+'_'+arm['actor'])
            for a in measurements(spec,rows,m,b,f):
                for scope in scopes:
                    panels[scope,a['case']].append(a)
        for (scope,c),group in sorted(panels.items()):
            yield dict(scope=scope,case=c,method=m,clock_s=b,fraction=f,
                       expected_magnitude=target(c,m),**summarize(group))


def publish(source,root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks,refs = design(source,root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed study')
    data = list(local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs)))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summary(plan,data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(data),
                   windows=sum(len(r) for _,r in data),report=digest(Path(__file__)),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=NAMES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.root,a.folder,a.publish)
