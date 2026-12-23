"""Validate paired decisions and count all six finishes once per development exposure."""
import argparse
from collections import Counter
import csv
from itertools import product
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from .paired_paint import (ACTORS,METHODS,MODES,ROOT,PROBES,VARIANTS,aggregate,decide,
                           evaluate,inputs,load_paint,plan,read,table)
from .recordings import Recording
from .reserve_protocol import digest,files,PROJECT,identifier,write_once


def stability(actor,data):
    if set(data)!=set(VARIANTS) or not data['original'] or actor not in ACTORS:
        raise ValueError('missing finish, empty clip or invalid actor')
    totals = {method:Counter() for method in METHODS}
    for values in zip(*(data[v] for v in VARIANTS),strict=True):
        for v in values:
            if v is not None and (set(v)!=set(METHODS) or
                    v!=dict(**decide(v['base'],v['stock']),stock=v['stock'])):
                raise ValueError('inconsistent dual-head policy')
        for method,result in totals.items():
            labels = [v[method] if v is not None else None for v in values]
            types = set(labels)-{None}
            result.update(n=1,stock_finish_correct=int(labels[0]==actor),
                          all_correct=int(labels==[actor]*len(labels)),
                          any_wrong=int(bool(types-{actor})),no_type=int(not types),
                          all_labeled=int(None not in labels),
                          two_types=int(len(types)>1),
                          some_missing_type=int(bool(types) and None in labels),
                          changed=int(len(set(labels))>1),
                          detection_changed=int(any(v is None for v in values)
                                                and not all(v is None for v in values)))
    return totals


def check_table(path,rows):
    with path.open(encoding='utf8') as f:
        observed = list(csv.DictReader(f))
    expected = [{k:str(v) if v is not None else '' for k,v in row.items()} for row in rows]
    if Counter(map(identifier,observed))!=Counter(map(identifier,expected)):
        raise ValueError('inconsistent '+path.name)


def step_count(scene,stride):
    last = float('-inf')
    accepted = 0
    for t in scene[::stride]:
        if not isfinite(t):
            raise ValueError('invalid recording clock')
        if t>last:
            accepted += 1
            last = t
    return accepted*len(VARIANTS)


def groups(rows):
    for method,area in product(METHODS,PROBES):
        data = [{k:v for k,v in row.items() if k not in ('actor','phase','policy','variant')}
                for row in rows if row['policy']==method and row['variant'] in PROBES[area]]
        yield dict(policy=method,area=area,**aggregate(data))


def checked(seed):
    folder = ROOT/f'PairedPaint{seed}'
    receipt = read(folder/'receipt.json')
    models,paths = inputs(seed)
    spec = plan(seed,models,paths)
    if spec!=receipt['spec'] or set(receipt['tables'])!={'samples.csv','totals.csv','timing.csv'}:
        raise ValueError('different recipe or study inputs')
    for filename,h in receipt['tables'].items():
        if digest(folder/filename)!=h:
            raise ValueError('modified paint results')
    samples,stable,times = {},[],[]
    for phase,actor in product(MODES,ACTORS):
        file = f'{actor}_{phase}.json'
        item = read(folder/file)
        sample = item['data']
        if (item['sha256']!=identifier(sample) or receipt['records'][file]!=item['sha256']
                or sample['identity']!=dict(actor=actor,phase=phase,plan=identifier(spec))):
            raise ValueError('modified decision history')
        counts = stability(actor,sample['data'])
        stable.extend(dict(seed=seed,actor=actor,phase=phase,policy=k,**c) for k,c in counts.items())
        t = sample['timing']
        n = step_count(Recording(paths[actor,phase]).scene,spec['stride'])
        if (t['frames']!=n or not 0<=t['over_budget']<=t['frames']
                or not 0<=t['ms50']<=t['ms95'] or not isfinite(t['ms95'])):
            raise ValueError('incomplete timing')
        times.append(dict(actor=actor,phase=phase,**t))
        samples[actor,phase] = sample
    controls = {k:load_paint(ROOT,f,seed) for k,f in [('base','Balanced'),('stock','Detect')]}
    rows = evaluate(samples,controls)
    if len(receipt['records'])!=len(samples):
        raise ValueError('unexpected clip')
    check_table(folder/'samples.csv',rows)
    check_table(folder/'timing.csv',times)
    check_table(folder/'totals.csv',groups(rows))
    return rows,stable,times,digest(folder/'receipt.json')


def pool(rows,stable):
    variants,overall = [],[]
    areas = {**PROBES,**{v:(v,) for v in VARIANTS[1:]}}
    for actor,policy in product(('all',*ACTORS),METHODS):
        scope = dict(actor=actor,policy=policy)
        counts = [r for r in stable if r['policy']==policy and actor in ('all',r['actor'])]
        total = {k:sum(r[k] for r in counts) for k in counts[0] if k not in ('actor','phase','policy','seed')}
        overall.append(dict(**scope,**total))
        for area,edits in areas.items():
            group = [{k:v for k,v in r.items() if k not in ('actor','phase','policy','variant','seed')}
                     for r in rows if r['policy']==policy and actor in ('all',r['actor']) and r['variant'] in edits]
            stats = aggregate(group)
            if (stats['n']!=total['n']*len(edits) or
                    stats['original_correct']!=total['stock_finish_correct']*len(edits)):
                raise ValueError('stock denominators differ')
            variants.append(dict(**scope,area=area,**stats))
    return overall,variants


def study(dest,seeds):
    if not seeds or len(set(seeds))!=len(seeds) or dest.exists():
        raise ValueError('expected unique seeds and unused destination')
    rows,stable,times,receipts = [],[],[],{}
    for seed in seeds:
        detail,counts,ms,h = checked(seed)
        rows.extend(dict(seed=seed,**r) for r in detail)
        stable.extend(counts)
        times.extend(dict(seed=seed,**r) for r in ms)
        receipts[str(seed)] = h
    overall,variants = pool(rows,stable)
    with TemporaryDirectory(dir=dest.parent) as work:
        stage = Path(work)/'audit'
        stage.mkdir()
        for key,results in dict(stability=overall,variants=variants,by_clip=stable,timing=times).items():
            table(stage/(key+'.csv'),results)
        dependencies = {p.relative_to(PROJECT).as_posix():digest(p) for p in files()}
        write_once(stage/'receipt.json',dict(receipts=receipts,code=digest(Path(__file__)),
                   audit_time_dependencies=dependencies,
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return overall


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('seeds',type=int,nargs='+')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local experiment name')
    for r in study(ROOT/args.name,sorted(args.seeds)):
        if r['actor']=='all':
            print(*(r[k] for k in ('policy','n','all_correct','any_wrong','no_type','two_types','changed')))
