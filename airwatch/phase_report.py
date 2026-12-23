"""Audit analytical phase sensitivity with counterfactual noisy controls for every condition."""
import argparse
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .phase_campaign import protocol,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles

METHODS = ('step','adaptive','optical','scaled')


def collect(folder,partial=False):
    plan = read(folder/'plan.json')
    if dict(protocol(plan['repeats']),code=plan['code'])!=plan:
        raise ValueError('different sensitivity design')
    rows = []
    stations = {}
    for spec,obj in local_replay.collect(folder,schedule(plan),validate,partial):
        station = (spec['actor'],spec['phase'],spec['seed'])
        if stations.setdefault(station,obj['reference'])!=obj['reference']:
            raise ValueError('sensor setting changed trajectory')
        control = obj['rows'][0]
        if control['case']!='noisy':
            raise ValueError('missing control')
        for row in obj['rows']:
            rows.append(dict(spec,**row,**obj['reference'],control=control))
    return rows


def strata(r):
    distance = ('under_1km','1_to_2km','2_to_4km','over_4km')[bisect_right((1000,2000,4000),r['range_m'])]
    view = ('nose','side','tail')[bisect_right((30,150),r['aspect_deg'])]
    speed = ('under_20mps','20_to_60mps','over_60mps')[bisect_right((20,60),r['speed_mps'])]
    bank = 'banked' if abs(r['bank_deg'])>=10 else 'low_bank'
    altitude = 'high' if r['height_above_eye_m']>=100 else 'low'
    return ('all',r['actor'],r['phase'],distance,view,speed,bank,altitude)


def response(row,name):
    if name in ('step','adaptive'):
        return row[name+'_aligned']
    return row[name+'_s'] is not None


def quiet(row,name):
    c = row['control']
    return not c['early_'+name] and c[name+'_s'] is None


def aggregate(rows,details=True):
    case = rows[0]['case']
    out = dict(windows=len(rows),stations=len({(r['actor'],r['phase'],r['seed']) for r in rows}))
    for m in METHODS:
        alerts = [r for r in rows if r[m+'_s'] is not None]
        out[m+'_early'] = sum(r['early_'+m] for r in rows)
        out[m+'_alerts'] = len(alerts)
        if case=='noisy':
            continue
        quiet_rows = [r for r in rows if quiet(r,m)]
        out[m+'_quiet'] = len(quiet_rows)
        if case=='drift2' and m in ('step','adaptive'):
            continue
        matches = [r for r in quiet_rows if response(r,m)]
        out[m+'_paired'] = len(matches)
        if details:
            quantiles(out,m+'_delay_s',[r[m+'_s'] for r in matches])
            if m in ('step','adaptive'):
                out[m+'_supported'] = sum(r[m+'_support'] for r in matches)
                out[m+'_5m'] = sum(r[m+'_error_m']<=5. for r in matches)
                for q in ('error_m','vertical_m'):
                    quantiles(out,m+'_'+q,[r[m+'_'+q] for r in matches])
    if case!='noisy':
        for base,scaled in (('step','adaptive'),('optical','scaled')):
            if case=='drift2' and base=='step':
                continue
            common = [r for r in rows if quiet(r,base) and quiet(r,scaled)]
            out[scaled+'_common'] = len(common)
            out[scaled+'_lost'] = sum(response(r,base) and not response(r,scaled) for r in common)
            out[scaled+'_gained'] = sum(not response(r,base) and response(r,scaled) for r in common)
            out[scaled+'_both'] = sum(response(r,base) and response(r,scaled) for r in common)
    if details:
        quantiles(out,'late_plane_m',[r['late_plane_error_m'] for r in rows if r['late_plane_error_m'] is not None])
        if case!='drift2':
            quantiles(out,'transverse_m',[r['transverse_m'] for r in rows])
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        groups['all',r['hz'],r['condition'],r['case']].append(r)
        # Geometry is shared across sensor settings. Show only matched noise
        # in stratified panels and never pool rates with different latency.
        if r['condition']=='matched':
            for scope in strata(r)[1:]:
                groups[scope,r['hz'],r['condition'],r['case']].append(r)
    for (scope,hz,condition,case),rows in sorted(groups.items()):
        yield dict(scope=scope,hz=hz,condition=condition,case=case,**aggregate(rows,scope=='all'))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        rows = list(summarize(data))
        for name,selected in [('conditions',True),('geometry',False)]:
            path = dest/(name+'.csv')
            table(path,[r for r in rows if (r['scope']=='all')==selected])
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),
                   lf_tables={p.name:digest(p) for p in dest.glob('*.csv')}))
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
        print('Completed windows',len(data))
        for r in summarize(data):
            if r['scope']=='all' and r['case']=='side25':
                print(*(r[k] for k in ('hz','condition','windows','step_paired','adaptive_paired',
                                       'optical_paired','scaled_paired')))
