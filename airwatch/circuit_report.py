"""Audit complete analytical circuit replays, accounting for duplicated detector exposure."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .cadence_campaign import RATES
from .circuit_campaign import schedule,validate
from .circuit_controls import CONDITIONS,PHASES,WARMUP
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def collect(folder,partial=False):
    plan = read(folder/'plan.json')
    if (plan['experiment']!='circuits839' or plan['rates']!=list(RATES)
            or plan['orders']!=[1,2] or plan['conditions']!=list(CONDITIONS)
            or plan['warmup']!=WARMUP or not 1<=plan['repeats']<=100
            or len(plan['tracks'])!=5 or sum(r['period'] for r in plan['tracks'].values())!=3720):
        raise ValueError('unexpected circuit design')
    out = []
    checked = local_replay.collect(folder,schedule(plan),
                                   lambda s,r:validate(s,r,plan['tracks']),partial)
    for spec,rows in checked:
        out.extend(dict(spec,**r) for r in rows)
    return out


def aggregate(rows):
    pairs = {(r['seed'],r['actor']) for r in rows}
    if len(pairs)!=len(rows):
        raise ValueError('duplicated circuit exposure')
    totals = {k:sum(r[k] for r in rows) for k in
              ('seconds','valid','invalid','tested','calibrated','raw','alarms','adjusted','cold_alarms')}
    phase_counts = Counter()
    repeats = defaultdict(Counter)
    for r in rows:
        phase_counts.update(r['phases'])
        v = repeats[r['seed']]
        for k in ('seconds','alarms','adjusted'):
            v[k] += r[k]
    result = dict(circuits=len(rows),seeds=len(repeats),hours=round(totals['seconds']/3600.,6),
                  **totals,removed=totals['alarms']-totals['adjusted'])
    for k in ('raw','alarms','adjusted'):
        result[k+'_per_hour'] = round(3600.*totals[k]/totals['seconds'],6)
        result[k+'_circuits'] = sum(r[k]>0 for r in rows)
        if k!='raw':
            rates = [3600.*v[k]/v['seconds'] for v in repeats.values()]
            result[k+'_seed_min'] = round(min(rates),6)
            result[k+'_seed_max'] = round(max(rates),6)
    result.update({'guarded_'+k:phase_counts[k] for k in PHASES})
    return result


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        for scope in ('all',r['actor']):
            groups[scope,r['hz'],r['order'],r['budget'],r['condition']].append(r)
    for (scope,hz,order,budget,condition),rows in sorted(groups.items()):
        yield dict(scope=scope,hz=hz,order=order,budget=budget,condition=condition,**aggregate(rows))


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   report=digest(Path(__file__)),lf_tables={path.name:digest(path)},detector_rows=len(data)))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--publish',type=Path)
    args = parser.parse_args()
    if args.publish:
        publish(args.folder,args.publish)
    else:
        rows = collect(args.folder,partial=True)
        n = sum(r['budget']==1.5 and r['order']==1 for r in rows)//(5*len(RATES)*len(CONDITIONS))
        print('Detector rows',len(rows),'complete repeats',n)
        print('hz condition hours tested raw guarded adjusted')
        for r in summarize([r for r in rows if r['seed']<n]):
            if r['scope']=='all' and r['order']==2 and r['budget']==2.25:
                print(*(r[k] for k in ('hz','condition','hours','tested','raw','alarms','adjusted')))
