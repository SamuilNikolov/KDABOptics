"""Paired fixed-endpoint sign, support and optical assumption checks."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .elevation import at_cap
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .span_component_campaign import SOURCES, design, validate
from .span_component_trial import CASES, CONTROLS
from .span_components import AXES, FRACTIONS, interval
from .step_report import quantiles

CAPS = (50.,200.,500.)


def results(spec,rows,method,axis,allowance):
    j = AXES.index(axis)
    measures = {}
    for r in rows:
        case = r['case']
        target = CASES[case][j]*(-1)**spec['seed']
        scale = method=='span'
        a = r['span'] if scale else r['bearing']
        link = r['link'] if scale else r['bearing_link']
        estimated = a['status']=='estimated'
        valid = link=='verified' and estimated
        v = dict(link=link,estimated=estimated,valid=valid,sign=0,target=target,
                 fits_limits=False,scale_ok=False,angle_ok=False)
        if estimated:
            b = interval(a[axis],allowance) if scale else at_cap(a,allowance)
            v['sign'] = b['sign']
            if valid:
                h = a[axis]['estimate_m'] if scale else a['estimate_m']
                v.update(error_m=abs(h-target),bias_m=h-target,width_m=b['high_m']-b['low_m'],
                         covered=b['low_m']<=target<=b['high_m'])
                if scale:
                    q = r['audit']
                    v.update(q,scale_ok=q['max_fraction']<=allowance,angle_ok=q['max_deg']<=.05)
                    v['fits_limits'] = v['scale_ok'] and v['angle_ok']
        measures[case] = v
    for case,a in measures.items():
        ctrl = measures.get(CONTROLS[axis].get(case))
        quiet = bool(ctrl and ctrl['valid'] and not ctrl['sign'])
        yield dict(a,case=case,quiet=quiet,paired=quiet and a['valid'] and a['sign']*a['target']>0)


def summarize(group,method):
    valid = [r for r in group if r['valid']]
    yes = [r for r in valid if r['sign']]
    hits = [r for r in yes if r['paired']]
    out = dict(windows=len(group),valid=len(valid),unknown=sum(r['link']=='unknown' for r in group),
               wrong=sum(r['link']=='wrong' for r in group),
               unavailable=sum(r['link']=='unavailable' for r in group),
               outside=sum(r['link']=='verified' and not r['estimated'] for r in group),
               raw=sum(bool(r['sign']) for r in group),confirmed=len(yes),
               correct=sum(r['sign']*r['target']>0 for r in yes),
               reversed=sum(r['sign']*r['target']<0 for r in yes),
               false_sign=sum(r['target']==0 for r in yes),
               covered=sum(r['covered'] for r in valid),quiet=sum(r['quiet'] for r in group),
               common=sum(r['quiet'] for r in valid),paired=len(hits),
               paired_within_2m=sum(r['error_m']<=2 for r in hits),
               paired_within_25m=sum(r['error_m']<=25 for r in hits))
    for k in ('error_m','bias_m','width_m'):
        quantiles(out,k,[r[k] for r in valid])
    if method=='span':
        for k in ('fits_limits','scale_ok','angle_ok'):
            out[k] = sum(r[k] for r in valid)
        out['paired_inside'] = sum(r['fits_limits'] for r in hits)
        out['missed_interval_inside'] = sum(r['fits_limits'] and not r['covered'] for r in valid)
        for k in ('max_fraction','max_deg','mean_range_bias_m','visual_up_bias_m'):
            quantiles(out,k,[r[k] for r in valid])
    return out


def summary(plan,data):
    settings = [('bearing','up',b) for b in CAPS]
    settings += [('span',k,f) for k in AXES for f in FRACTIONS]
    for m,k,value in settings:
        panels = defaultdict(list)
        for spec,rows in data:
            name = spec['clip']
            if plan['source']=='cadence':
                scopes = ('all',*name.rsplit('_',2))
            else:
                arm = plan['arms'][name]
                key = str(arm['width'])+'_'+arm['method']
                scopes = ('all',key,key+'_'+arm['phase'],key+'_'+arm['actor'])
            for r in results(spec,rows,m,k,value):
                for scope in scopes:
                    panels[scope,r['case']].append(r)
        for (scope,c),group in sorted(panels.items()):
            yield dict(scope=scope,case=c,method=m,axis=k,allowance=value,**summarize(group,m))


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
    p.add_argument('source',choices=SOURCES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.source,a.root,a.folder,a.publish)
