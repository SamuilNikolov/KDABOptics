"""Paired time, distance at first alarm and trend accuracy on long analytical ramps."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .ramp_campaign import protocol, schedule, validate
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .step_report import quantiles

NULL = ('noisy','delay','radial25')
DEADLINES = (5,10,20,30,45)


def paired(data):
    """A quiet comparison must last the whole minute. Neither arm may start active."""
    measures, trends = defaultdict(list),defaultdict(list)
    for spec,block in data:
        results = block['results']
        for case,trial in results.items():
            # Each control's quiet column counts its own uninterrupted
            # quiet trials, so the denominator matches its intervention.
            ref = results['delay' if case in ('delay','side1_delay') else 'noisy']
            groups = [(spec['condition'],'all')]
            if spec['condition']=='matched':
                groups.append(('matched',spec['phase']))
            for p,q in zip(trial['positions'],ref['positions'],strict=True):
                k = p['method']
                quiet = not (p['early'] or q['early'] or q['first'])
                for condition,scope in groups:
                    if scope=='all' or k=='fast':
                        measures[condition,scope,case,k].append((p,quiet))
            # Store links to original rows. No additional noise draws are implied.
            for a,b in zip(trial['trends'],ref['trends'],strict=True):
                for r,s in zip(a['alarms'],b['alarms'],strict=True):
                    k = r['method']
                    idx = next(i for i,p in enumerate(trial['positions']) if p['method']==k)
                    p,q = trial['positions'][idx],ref['positions'][idx]
                    trends[spec['condition'],case,k,a['duration'],r['clock']].append((a,r,s,p,q))
    return measures,trends


def position_summary(groups):
    for (cond,scope,c,k),group in sorted(groups.items()):
        hits = [p['first'] for p,quiet in group if p['first'] and quiet and c not in NULL]
        totals = dict(condition=cond,scope=scope,case=c,method=k,windows=len(group),
                      early=sum(p['early'] for p,_ in group),
                      raw=sum(p['first'] is not None for p,_ in group),
                      quiet=sum(q for _,q in group),paired=len(hits))
        for t in DEADLINES:
            totals[f'by_{t}s'] = sum(x['time_s']<=t for x in hits)
        for field in ('time_s','change_m','transverse_m','mean_error_m','current_error_m'):
            quantiles(totals,field,[x[field] for x in hits])
        yield totals


def trend_summary(groups):
    for (cond,c,k,d,clock),group in sorted(groups.items()):
        out = dict(condition=cond,case=c,method=k,duration=d,clock=clock,windows=len(group))
        for field in ('early','raw','quiet','paired','final','common_quiet','mean_only','trend_only',
                      'both','neither','earlier','rate_within_025','rate_within_05',
                      'target_above_floor','aligned_rate','aligned_final'):
            out[field] = 0
        times,leads,errors = [],[],[]
        for a,r,s,p,q in group:
            quiet = not (r['early'] or s['early'] or s['first_s'] is not None)
            eligible = quiet and not (p['early'] or q['early'] or q['first'])
            out['early'] += r['early']
            out['raw'] += r['first_s'] is not None
            out['quiet'] += quiet
            out['common_quiet'] += eligible
            error = a['error_mps']
            errors.append(error)
            out['rate_within_025'] += error<=.25
            out['rate_within_05'] += error<=.5
            # Exclude near-zero true transverse slopes from directional scoring.
            # A positive dot product is a correct half-plane, not a heading estimate.
            target = a['target']
            if sum(x*x for x in target)>=.1**2:
                out['target_above_floor'] += 1
                aligned = sum(x*y for x,y in zip(target,a['rate'],strict=True))>0
                out['aligned_rate'] += aligned
                out['aligned_final'] += aligned and quiet and r['final']
            if c in NULL:
                continue
            if quiet and r['first_s'] is not None:
                times.append(r['first_s'])
                out['paired'] += 1
                out['final'] += r['final']
            if not eligible:
                continue
            if p['first'] and r['first_s'] is not None:
                out['both'] += 1
                lead = p['first']['time_s']-r['first_s']
                if lead>0.:
                    out['earlier'] += 1
                    leads.append(lead)
            elif p['first']:
                out['mean_only'] += 1
            elif r['first_s'] is not None:
                out['trend_only'] += 1
            else:
                out['neither'] += 1
        quantiles(out,'time_s',times)
        quantiles(out,'lead_s',leads)
        quantiles(out,'error_mps',errors)
        yield out


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan = read(folder/'plan.json')
    if plan!=protocol():
        raise ValueError('changed drift experiment')
    data = list(local_replay.collect(folder,schedule(plan),validate))
    positions,trends = paired(data)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        hashes = {}
        for name,summary in [('positions',position_summary(positions)),('trends',trend_summary(trends))]:
            path = dest/(name+'.csv')
            table(path,list(summary))
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(data),stations=len(data),
                   report=digest(Path(__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
