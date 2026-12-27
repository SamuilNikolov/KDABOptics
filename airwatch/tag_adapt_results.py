"""Compare unknown-clock rules with a fixed 50 ms assumption on matched tracks."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import tag_adapt as adapt
from . import aid_floor as aid
from .age_results import ratio
from .aid_results import score
from .endpoint_fit import constrain
from .receiver_results import save

PANELS = dict(previous=(adapt.steady,'TagPrecision'),fresh=(adapt.transfer,'TagTransfer'))


def limits(q,model,old):
    base = dict(adapt.components(q))['uniform']
    for name,key in (('fixed','both'),('stress','stress')):
        cut = old['cuts'][key]['verified'][0]
        yield name,'uniform',cut,adapt.lower(base,cut)
    for name in adapt.MODES:
        for key,d in adapt.apply(q,model,name).items():
            yield name,key,model['cuts'][name][key],d


def summarize(panel,case,records):
    def group(v):
        return v.reshape(10,-1).sum(1)
    for (cal,key),(cut,stats) in records.items():
        row = dict(panel=panel,case=case,calibration=cal,method=key,cut=cut)
        ref = records['fixed','uniform'][1]
        baseline = records[cal,'uniform'][1]
        for name in ('triplets','eligible','claimed','supported','by6','within5',
                     'start_ahead','start_behind','control','excessive','any_excess'):
            v = stats[name]
            row[name] = int(v.sum())
            if name in ('supported','by6','within5','control','any_excess'):
                denom = group(stats['triplets' if name in ('control','any_excess') else 'eligible'])
                for tag,other in (('fixed',ref),('uniform',baseline)):
                    delta = group(v.astype(float)-other[name])
                    row[name+'_'+tag+'_pp'],row[name+'_'+tag+'_se'] = ratio(delta,denom)
        n = row['supported']
        row['mae_m'] = round(float(stats['sum_error'].sum())/n,4) if n else ''
        yield row


def collapse(all_cases):
    """Pool shifted opportunities but count any failure across the paired clocks once."""
    out = {}
    for key,(cut,first) in all_cases[0].items():
        values = {}
        for name in first:
            stack = np.stack([r[key][1][name] for r in all_cases])
            values[name] = (stack.max(0) if name in ('triplets','control','any_excess')
                            else stack.sum(0))
        out[key] = cut,values
    return out


def results(root,spec):
    model = adapt.validate(spec)
    old = aid.validate(json.loads(aid.MODEL.read_text()))
    for panel,(study,folder) in PANELS.items():
        dataset = study.data(root/folder,'test')
        role,start,n = study.SETS['test']
        size = np.array([study.design('test',i,name)[0] for i in range(start,start+n)
                         for name in study.clips(role)])
        all_cases = []
        for j,case in enumerate(study.CASES):
            mask = np.arange(len(dataset[-1])//3)%len(study.CASES)==j
            meta,rows,x,ns = aid.take(dataset,mask)
            q = adapt.prepare(rows,x,ns)
            labels = aid.targets(meta)
            records = {}
            for cal,key,cut,d in limits(q,model,old):
                point = constrain({'p':q['v']['point']},d)['p']
                records[cal,key] = cut,score(d,(point,0.,1.,q['active']),ns,labels,size,10.)
            yield from summarize(panel,case,records)
            all_cases.append(records)
        yield from summarize(panel,'group',collapse(all_cases))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=adapt.MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        adapt.freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
