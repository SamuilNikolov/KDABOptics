"""Five-report ablation with and without the longer eligibility requirement."""
import argparse
import json
from pathlib import Path

from . import image_cache_results as scoring
from . import image_context as model
from . import image_epoch_results as report
from . import image_geometry_results as geometry
from . import image_geometry_trials as repeat
from .receiver_results import save


def unrestricted(ds,weights):
    for idx,ok,x,labels,y in model.base.arms(ds):
        yield idx,ok,dict(broad=model.base.infer(x[ok],weights['broad'])),labels,y


def evaluate(root,spec,previous):
    with repeat.registered(repeat.CONTEXT) as split:
        groups = list(report.masks(split))
    ds = repeat.data(root,name=repeat.CONTEXT)
    rows,pairs = [],[]
    for name in model.cache.CASES:
        sample = model.cache.variant(ds,name,'context')
        onset = scoring.first_displaced(sample)
        values = scoring.predictions(sample,spec,observe=model.observations)
        values.update(scoring.predictions(sample,previous,observe=unrestricted))
        for (method,policy),out in values.items():
            keys = dict(cache=name,method=method,policy=policy)
            for group,mask in groups:
                if group not in ('all','DA62','A320neo') and (
                        name not in ('original','pair','deep') or policy!='several'):
                    continue
                rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
            for ref in ('broad','short','five'):
                pairs.append(dict(**keys,reference=ref,**geometry.paired(out,values[ref,policy])))
        print(name,len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--reference',type=Path,default=model.cache.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    previous = model.cache.validate(json.loads(a.reference.read_text()))
    if previous['weights']['broad']!=spec['weights']['frozen']:
        p.error('different three-fix weights')
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,spec,previous),strict=True):
        save(path,rows)
