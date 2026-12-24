"""Compare first decisions, repeated confirmation and immutable first responses with later estimates."""
import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from .sequence_data import records
from .sequence_fit import load
from .sequence_policy import rules,revisions
from .transfer_eval import first,median,paired
from .transfer_model import load as load_first
from .transfer_stream import DEFAULT
from .transfer_train import threshold


@dataclass
class Pool:
    seeds: np.ndarray
    profiles: np.ndarray
    types: np.ndarray
    shifts: np.ndarray
    controls: np.ndarray
    idx: np.ndarray
    elapsed: np.ndarray
    x: np.ndarray
    time: np.ndarray
    post: np.ndarray
    verified: np.ndarray


def collect(stream):
    meta,idx,rows = [],[],[]
    for rec in stream:
        group = len(meta)
        for amount,seq in sorted(rec['rows'].items(),key=lambda it:abs(float(it[0]))):
            if len(meta)==group and float(amount)!=0.:
                raise ValueError('missing matched control')
            idx.extend([len(meta)]*len(seq))
            rows.extend(seq)
            meta.append((rec['seed'],rec['profile'],rec['clip'].split('_')[-1],float(amount),group))
    idx = np.array(idx)
    t,post,link,x = zip(*rows)
    # The detector gets successive time differences only, reset at every stream boundary.
    elapsed = np.r_[0.,np.where(idx[1:]==idx[:-1],np.round(np.diff(t),6),0.)]
    return Pool(*(np.asarray(a) for a in zip(*meta)),idx,elapsed,np.asarray(x,'f'),
                np.asarray(t),np.asarray(post),np.asarray(link)=='verified')


def candidates(data,model,nets):
    return rules(data.idx,data.elapsed,data.x,model,nets)


def calibrate(data,model,nets):
    if np.any(data.shifts!=0.):
        raise ValueError('only clean histories may set thresholds')
    result = {}
    for name,d in candidates(data,model,nets):
        result[name] = threshold(data.profiles,data.idx,d.score)
    return result


def outcome(data,take,update,name,decision):
    """All alignment checks happen after the selected indices are fixed."""
    hit = take>=0
    clean_hit = hit[data.controls]
    at = np.maximum(take,0)
    latest = np.maximum(update,0)
    if np.any((update<take) | ((take<0)!=(update<0))):
        raise ValueError('cannot revise a missing or future response')
    bad = np.zeros(len(take),bool)
    if name!='unlinked_motion':
        for depth in range(decision.depth):
            bad |= hit & ~data.verified[at-depth]
    # Score the first announcement independently of any later link failure.
    bad_revision = hit & (latest!=at) & ~data.verified[latest]
    amount = data.shifts
    base = data.x[at,1]
    adjusted = decision.distance[latest]
    valid = hit & ~clean_hit & ~bad & (data.post[at]>0) & (base*amount>0.)
    rawerr = abs(base-amount)
    err = abs(adjusted-amount)
    accurate = valid & ~bad_revision & (adjusted*amount>0.) & (err<=5.)
    after = data.x[at,9]
    return dict(false=clean_hit,responded=hit,wrong_link=bad,wrong_revision=bad_revision,
                signed=valid,within5=valid & (rawerr<=5.),
                corrected=accurate,ahead=accurate & (amount>0.),behind=accurate & (amount<0.),
                one_fix=valid & (data.post[at]==1),mixed=valid & (data.post[at]<after),
                revised=valid & (latest!=at),delay=np.where(valid,data.time[at],np.nan),
                extra=np.where(valid,data.time[latest]-data.time[at],np.nan),
                error=np.where(valid & ~bad_revision,err,np.nan),raw_error=np.where(valid,rawerr,np.nan))


def decide(data,model,nets,cuts):
    results = {}
    n = len(data.shifts)
    for name,d in candidates(data,model,nets):
        take = first(data.idx,d.score>cuts[name],n)
        results[name] = outcome(data,take,take,name,d)
        if name in ('first','history'):
            initial,latest = revisions(data.idx,data.elapsed,data.x,d.score,cuts[name],d.distance)
            if not np.array_equal(initial,take[:len(initial)]):
                raise ValueError('revision changed first response')
            update = take.copy()
            update[:len(latest)] = latest
            results[name+'_revision'] = outcome(data,take,update,name,d)
    return results


def summarize(data,results):
    for p in sorted(set(data.profiles)):
        for size in sorted(set(abs(data.shifts))-{0.}):
            use = (data.profiles==p) & (abs(data.shifts)==size)
            n = int(use.sum())
            for name,a in results.items():
                r = dict(profile=p,size=int(size),rule=name,controls=n//2,n=n)
                for k,v in a.items():
                    if v.dtype==bool:
                        r[k] = int(v[use].sum())//(2 if k=='false' else 1)
                    else:
                        r[k+'_p50'] = median(v[use])
                ref = name.removesuffix('_revision') if name.endswith('_revision') else 'first'
                for label,baseline in [('vs_first',results['first']['corrected']),
                                       ('vs_raw',a['within5']),('vs_initial',results[ref]['corrected'])]:
                    r[label+'_pp'],r[label+'_se'] = paired(a['corrected'][use].astype(float),
                                                           baseline[use].astype(float),data.seeds[use])
                yield r


def write_csv(path,table):
    with path.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)


def run(folder,path,dest,roles):
    model = load_first(DEFAULT)['continuous']
    nets = load(path)
    controls = collect(records(folder,'calibrate'))
    cuts = calibrate(controls,model,nets)
    dest.mkdir(exist_ok=False)
    (dest/'cuts.json').write_text(json.dumps(cuts,indent=2,allow_nan=False)+'\n',encoding='utf8')
    stats = []
    for name,d in candidates(controls,model,nets):
        hits = first(controls.idx,d.score>cuts[name],len(controls.shifts))>=0
        for p in sorted(set(controls.profiles)):
            use = controls.profiles==p
            stats.append(dict(profile=p,rule=name,n=int(use.sum()),false=int(hits[use].sum()),
                              cut=cuts[name]))
    write_csv(dest/'calibration.csv',stats)
    for role in roles:
        test = collect(records(folder,role))
        table = list(summarize(test,decide(test,model,nets,cuts)))
        write_csv(dest/(role+'.csv'),table)
        print(role,len(table),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('folder','model','dest'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--roles',choices=['test','stress'],nargs='+',default=['test','stress'])
    args = parser.parse_args()
    run(args.folder,args.model,args.dest,args.roles)
