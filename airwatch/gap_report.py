"""Publish matched packet-loss results, keeping unavailable measurements in the denominator."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .gap_campaign import design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import RADIUS95,quantiles


def collect(source,steps,folder,partial=False):
    plan,tasks,refs = design(source,steps,verify_code=False)
    stored = read(folder/'plan.json')
    # Output may be audited separately from the source checkout used to run it.
    if dict(plan,code=stored['code'])!=stored:
        raise ValueError('changed gap protocol or reference pairs')
    data = []
    for spec,rows in local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs),partial):
        weather,phase,actor = spec['clip'].rsplit('_',2)
        ref = refs[spec['seed'],spec['clip'],spec['hz']]
        strict = {}
        for row in rows:
            if row['budget']==1.5:
                strict[row['order'],row['case']] = row
            baseline = ref[row['order']]['baseline'] if row['case']=='side25' else None
            data.append(dict(spec,**row,weather=weather,phase=phase,actor=actor,
                             strict=strict[row['order'],row['case']],baseline=baseline))
    return data


def supported(r):
    return r['aligned'] and r['support'] and r['correct_link']


def aggregate(rows):
    case = rows[0]['case']
    changed = case!='noisy'
    bracketed = [r for r in rows if changed and r['aligned']]
    verified = [r for r in bracketed if supported(r)]
    # Reference orientation and bracket correctness are evaluator diagnostics.
    # The online alert has neither. An earlier off-time decision can displace
    # the correct peak even though the set of tested peaks only gets larger.
    out = dict(windows=len(rows),clips=len({r['clip'] for r in rows}),
               eligible=sum(r['eligible'] for r in rows),
               no_opportunities=sum(not r['opportunities'] for r in rows),
               early=sum(r['early_guarded']>0 for r in rows),
               raw=sum(r['peaks']>0 for r in rows),alarm=sum(r['guarded']>0 for r in rows),
               multi=sum(r['guarded']>1 for r in rows),
               optical_available=sum(r['visual']=='available' for r in rows),
               broken_link=sum(r['visual']=='broken_link' for r in rows),
               unverified_link=sum(r['visual']=='available' and not r['correct_link'] for r in rows),
               support=sum(r['support'] for r in rows),
               new_alarms=sum(r['guarded']>0 and not r['strict']['guarded'] for r in rows))
    if changed:
        out.update(aligned=len(bracketed),verified=len(verified),
                   gained=sum(r['aligned'] and not r['strict']['aligned'] for r in rows),
                   lost=sum(not r['aligned'] and r['strict']['aligned'] for r in rows),
                   verified_gained=sum(supported(r) and not supported(r['strict']) for r in rows),
                   verified_lost=sum(supported(r['strict']) and not supported(r) for r in rows),
                   inside_nominal_95=sum(r['scaled_error']<=RADIUS95 for r in bracketed),
                   within_5m=sum(r['vector_error_m']<=5 for r in bracketed),
                   verified_plane_5m=sum(r['plane_error_m']<=5 for r in verified))
    if case=='side25':
        out.update(baseline=sum(r['baseline']['alert_s'] is not None for r in rows),
                   extra_aligned=sum(r['baseline']['alert_s'] is None for r in bracketed),
                   extra_verified=sum(r['baseline']['alert_s'] is None for r in verified))
    for field in ('alert_s','bracket_s','vector_error_m','vertical_error_m','scaled_error'):
        quantiles(out,field,[r[field] for r in bracketed])
    quantiles(out,'verified_plane_m',[r['plane_error_m'] for r in verified])
    return out


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['weather'],r['phase'],r['actor']):
            groups[scope,r['hz'],r['order'],r['budget'],r['case']].append(r)
    for (scope,hz,order,budget,case),group in sorted(groups.items()):
        yield dict(scope=scope,hz=hz,order=order,budget=budget,case=case,**aggregate(group))


def publish(source,steps,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source,steps,folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)/'tables'
        work.mkdir()
        path = work/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(work/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)},windows=len(data)))
        work.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('steps',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.source,args.steps,args.folder,args.publish)
    else:
        data = collect(args.source,args.steps,args.folder,partial=True)
        seeds = len({(r['clip'],r['hz'],r['seed']) for r in data})//96
        print('Rows',len(data),'complete repeats',seeds)
        print('hz budget windows eligible alarms aligned verified gained lost error_m_p50')
        for r in summarize([r for r in data if r['seed']<seeds]):
            if r['scope']=='all' and r['case']=='side25' and r['order']==2:
                print(*(r[k] for k in ('hz','budget','windows','eligible','alarm','aligned','verified',
                                       'gained','lost','vector_error_m_p50')))
