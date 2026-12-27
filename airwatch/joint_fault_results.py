"""Paired accuracy when a spatial change and an invisible timing step coexist."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .age_transfer_trials import CONDITIONS,SIGNS
from .joint_fault_fit import GRID,CENTRE,posterior
from .joint_fault_learn import apply,fit,LEARNED
from .joint_fault_scores import manifest
from .joint_fault_trials import SETS,MODES,design
from .receiver_results import save
from .revision_trials import clips

POLICIES = ('raw','combined','motion','camera','flexible','profile','guarded')


def read_scores(folder,split):
    if json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('different evidence version')
    role,start,count = SETS[split]
    cases = CONDITIONS if split=='test' else ('clean','drift')
    variants = [('fresh','none')]+[(m,d) for m in MODES for d in SIGNS]
    for seed in range(start,start+count):
        expected = {(name,c,m,d) for name in clips(role) for c in cases for m,d in variants}
        for r in json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes())):
            expected.remove((r['name'],r['case'],r['channel'],r['direction']))
            if (r['seed']!=seed or set(r['arms'])!={'0','1','-1'} or
                    (r['size'],r['offset'])!=design(split,seed,r['name'])):
                raise ValueError('improperly paired evaluation')
            yield r
        if expected:
            raise ValueError('missing conditions')


def estimates(x):
    values = {k:x['estimates'][k] for k in ('raw','combined')}
    for m in ('motion','camera','flexible','profile'):
        p = posterior(np.array(x['curves'][m]))
        values[m] = values['raw']+x['speed']*float(p@GRID)
        if m=='flexible':
            values['guarded'] = values[m] if x['linked'] and p[CENTRE]<.2 else values['raw']
    return dict(values,**x.get('learned',{}))


def score(r,j,methods=estimates,policies=POLICIES):
    false = r['arms']['0'] is not None
    for key in ('1','-1'):
        event = r['arms'][key]
        truth = int(key)*r['size']
        eligible = bool(event and not event['early'] and event['verified'])
        valid = eligible and event['results'][0]['estimates']['raw']*truth>0.
        predictions = methods(event['results'][j]) if event else None
        def accurate(v):
            return valid and truth*v>0. and abs(v-truth)<=5.
        base = accurate(predictions['raw']) if predictions else False
        base_error = abs(predictions['raw']-truth) if eligible else 0.
        for m in policies:
            value = predictions[m] if predictions else 0.
            ok = accurate(value)
            error = abs(value-truth) if eligible else 0.
            yield m,dict(n=1,controls=int(key=='1'),false=false and key=='1',
                         response=event is not None,eligible=eligible,initial=valid,
                         within5=ok,paired=ok and not false,
                         gained=ok and not base and not false,lost=base and not ok and not false,
                         wrong=eligible and truth*value<0.,
                         error=error,delta=error-base_error)


def summary(source,split,policies=POLICIES,detail=False,pool=False):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
    role,start,count = SETS[split]
    if detail and (split!='test' or pool):
        raise ValueError('balanced cells require test split')
    for r in source:
        cell = (r['size'],r['offset']) if detail else ('','')
        for j,h in enumerate((0.,3.5)):
            for m,fields in score(r,j,policies=policies):
                cluster = groups[r['case'],r['channel'],r['direction'],h,m,*cell][r['seed']]
                for key,val in fields.items():
                    cluster[key] += float(val)
    if pool:
        for (case,_,_,h,m,_,_),src in list(groups.items()):
            for label in (case,'all'):
                combined = groups[label,'all','all',h,m,'','']
                for seed,v in src.items():
                    for key,val in v.items():
                        combined[seed][key] += val
    for (case,channel,direction,h,m,size,offset),cluster in sorted(groups.items()):
        expected = [s for s in range(start,start+count)
                    if not detail or design(split,s,'')==(size,offset)]
        multiple = 7 if channel=='all' else 1
        if case=='all':
            multiple *= len(CONDITIONS) if split=='test' else 2
        if set(cluster)!=set(expected) or any(
                a['controls']!=len(clips(role))*multiple for a in cluster.values()):
            raise ValueError('incomplete cluster')
        out = dict(case=case,channel=channel,direction=direction,horizon_s=h,method=m,
                   size_m=size,offset_s=offset,seeds=len(expected))
        fields = {k:np.array([cluster[s][k] for s in expected]) for k in next(iter(cluster.values()))}
        out.update({k:int(v.sum()) for k,v in fields.items() if k not in ('error','delta')})
        out['mae_m'] = round(float(fields['error'].sum())/out['eligible'],4) if out['eligible'] else ''
        # Group complete size by onset blocks to avoid comparing unequal
        # distributions of imposed changes between replication clusters.
        block = 12 if split=='test' and not detail else 1
        def group(x):
            return x.reshape(-1,block).sum(axis=1)
        out['change_pp'],out['se_pp'] = ratio(group(fields['gained']-fields['lost']),group(fields['n']))
        diff,se = ratio(group(fields['delta']),group(fields['eligible']))
        out['delta_mae_m'],out['se_mae_m'] = (round(v/100.,6) if v!='' else '' for v in (diff,se))
        yield out


def evaluate(folder,split,learn):
    if not learn:
        yield from read_scores(folder,split)
        return
    if split=='fit':
        raise ValueError('do not evaluate on fitting samples')
    train = list(read_scores(folder,'fit'))
    specs = [fit(train,j) for j in range(2)]
    del train
    batch = []
    for r in read_scores(folder,split):
        batch.append(r)
        if len(batch)>=512:
            yield from apply(batch,specs)
            batch = []
    yield from apply(batch,specs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=SETS,required=True)
    p.add_argument('--learn',action='store_true')
    p.add_argument('--detail',action='store_true')
    a = p.parse_args()
    policies = POLICIES+LEARNED if a.learn else POLICIES
    save(a.out,summary(evaluate(a.folder,a.split,a.learn),a.split,policies,a.detail,not a.detail))
