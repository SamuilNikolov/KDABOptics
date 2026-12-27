"""Do useful-vs-control scores improve sensitivity under hidden timing changes?"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import rebound_model as old
from . import rebound_trials as fixed
from . import return_pair
from . import return_trials as continuous
from .age_results import ratio
from .rebound_results import evaluate
from .receiver_results import save
from .return_model import MODEL,freeze,scores,validate
from .revision_trials import clips
from .split_scan_model import first_pass


def measure(meta,x,ns,truth,spec,pair):
    def decision(score,cut,distance):
        idx = first_pass(score,ns,cut)
        return evaluate(meta,ns,truth,idx,distance)
    records = dict(reference=decision(meta[:,fixed.META.index('reference')],.5,
                                      meta[:,fixed.META.index('ref_distance')]))
    cuts = {'reference':''}
    legacy = return_pair.previous()
    for k,(score,d) in old.scores(x,legacy['weights']).items():
        if k not in ('plain','camera'):
            continue
        cuts[k] = legacy['cuts'][k]['wide']
        records[k] = decision(score,cuts[k],d)
    distance,values = scores(x,spec['weights'])
    for k,score in values.items():
        cuts[k] = spec['cuts'][k]
        records[k] = decision(score,cuts[k],distance)
    bank = return_pair.branches(x,spec['weights'])
    for k,(score,d) in return_pair.combine(bank,pair['scales']).items():
        cuts[k] = pair['cuts'][k]
        records[k] = decision(score,cuts[k],d)
    return records,cuts


def layout(transfer,study=continuous):
    if transfer:
        first,n,cases = study.FIRST,study.N,study.CASES
        pairs = [study.design(i,name)[:2] for i in range(first,first+n)
                 for name in clips('test')]
    else:
        _,first,n = fixed.SETS['test']
        cases = fixed.CASES
        pairs = [fixed.design('test',i) for i in range(first,first+n)
                 for _ in clips('test')]
    names = np.tile(cases,len(pairs))
    size,offset = np.repeat(pairs,len(cases),axis=0).T
    for case in cases:
        base = names==case
        yield case,'all','all',base
        for lo,hi in ((10,20),(20,30),(30,50),(50,65)):
            yield case,f'{lo}-{hi}','all',base&(size>=lo)&(size<hi)
        for label,mask in (('before',offset< -1.),('near',abs(offset)<=1.),('after',offset>1.)):
            yield case,'all',label,base&mask


def summary(records,cuts,transfer,study=continuous,comparators=('reference','camera','motion','margin')):
    seeds = study.N if transfer else fixed.SETS['test'][2]
    blocks = seeds//12
    for case,size,offset,mask in layout(transfer,study):
        # Continuous size and onset draws give unequal cell counts. Keep
        # entire seed blocks intact even for empty strata.
        values = {k:{name:np.where(mask,v,0.).reshape(blocks,-1).sum(axis=1)
                     for name,v in data.items()} for k,data in records.items()}
        for method,total in values.items():
            out = dict(case=case,size_m=size,offset=offset,method=method,
                       cut=cuts[method],blocks=blocks)
            out.update({k:int(v.sum()) for k,v in total.items() if k!='error'})
            out['mae_m'] = (round(float(total['error'].sum())/out['eligible'],4)
                            if out['eligible'] else '')
            for name in ('false','within5','by6'):
                denom = total['controls' if name=='false' else 'n']
                out[name+'_pct'],out[name+'_se'] = ratio(total[name],denom)
                for label in comparators:
                    out[name+'_'+label+'_pp'],out[name+'_'+label+'_se'] = ratio(
                        total[name]-values[label][name],denom)
            yield out


def results(folder,spec,transfer=False,pair=None):
    validate(spec)
    if pair is None:
        pair = json.loads(return_pair.MODEL.read_text())
    dataset = continuous.data(folder) if transfer else old.data(folder,'test')
    yield from summary(*measure(*dataset,spec,pair),transfer)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    spec = freeze(a.folder/'Rebound',a.freeze) if a.freeze else json.loads(MODEL.read_text())
    pair = (return_pair.freeze(a.folder/'Rebound',spec['weights'],a.freeze.with_name('return_pair.json'))
            if a.freeze else None)
    save(a.out/'fixed.csv',results(a.folder/'Rebound',spec,pair=pair))
    save(a.out/'continuous.csv',results(a.folder/'Return',spec,True,pair))
