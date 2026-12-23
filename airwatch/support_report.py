"""Recheck transverse support on original phase-study decisions, without reselection."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from flight import Fleet
from . import local_replay
from .phase_campaign import protocol,schedule,validate
from .phase_inputs import scenario
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .score import table
from .support_replay import audit

REASONS = ('weak_projected_step','weak_optical_step','direction_or_size_conflict','supported')


def disposition(scene,spec,obj):
    control = obj['rows'][0]
    quiet = not control['early_adaptive'] and control['adaptive_s'] is None
    for row in obj['rows']:
        if row['case'] in ('noisy','drift2'):
            continue
        matched = quiet and row['adaptive_aligned']
        old = matched and row['adaptive_support']
        result = audit(scene,spec['hz'],obj['sign'],row) if old else None
        if result is not None and result['status'] not in REASONS:
            raise ValueError('unexpected support rejection')
        yield dict(**spec,case=row['case'],quiet=quiet,aligned=matched,original=old,
                   status=result['status'] if result else 'ineligible',
                   transverse_m=row['transverse_m'],error_m=row['adaptive_error_m'])


def collect(folder,partial=False):
    plan = read(folder/'plan.json')
    if plan!=protocol(plan['repeats']):
        raise ValueError('phase implementation differs from recorded trial')
    fleet = Fleet()
    data = []
    for spec,obj in local_replay.collect(folder,schedule(plan),validate,partial):
        scene = scenario(fleet,**spec)
        if scene.reference!=obj['reference']:
            raise ValueError('changed simulation geometry')
        data.extend(disposition(scene,spec,obj))
    return data


def aggregate(group):
    hist = Counter(r['status'] for r in group)
    old = [r for r in group if r['original']]
    retained = [r for r in old if r['status']=='supported']
    if len(old)!=sum(hist[k] for k in REASONS) or len(retained)!=hist['supported']:
        raise ValueError('screen created new support')
    return dict(windows=len(group),quiet=sum(r['quiet'] for r in group),
                aligned=sum(r['aligned'] for r in group),original=len(old),
                **{reason:hist[reason] for reason in REASONS},
                original_5m=sum(r['error_m']<=5. for r in old),
                supported_5m=sum(r['error_m']<=5. for r in retained))


def summarize(data):
    by_case = defaultdict(list)
    for r in data:
        by_case[r['hz'],r['condition'],r['case']].append(r)
    for (hz,condition,case),group in sorted(by_case.items()):
        yield dict(hz=hz,condition=condition,case=case,**aggregate(group))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('support_report','support_replay','transverse_guard')}
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(source=identifier(read(folder/'plan.json')),
                   split='development',rows=identifier(data),code=code,windows=len(data),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.folder,args.publish)
    else:
        data = collect(args.folder,partial=True)
        n = len(data)//6400
        print('Complete repeats',n)
        for r in summarize([r for r in data if r['seed']<n]):
            if r['hz']==5:
                print(*(r[k] for k in ('condition','case','windows','aligned','original','supported')))
