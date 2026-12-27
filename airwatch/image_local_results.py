"""Control calibration transfer test on independent, matched timing draws."""
import argparse
import json
from pathlib import Path

from . import image_cache_results as scoring
from . import image_epoch_results as report
from . import image_geometry_results as geometry
from . import image_local as model
from .receiver_results import save


def predictions(ds,network,spec,case):
    arms = {}
    for idx,scores,y in model.observe(ds,network['weights']):
        for method,(ok,pair,labels) in scores.items():
            for policy in model.POLICIES:
                for budget in model.RATES:
                    cut = model.cutoff(spec,method,policy,budget,case)
                    screen = model.base.select(ok,*pair,cut)
                    chosen = report.first(len(ds[1]),idx,screen,labels,y,method,0.,ds[3][:,0])
                    arms.setdefault((method,policy,budget),[]).append(chosen)
    return {key:report.outcomes(value) for key,value in arms.items()}


def evaluate(root,network,spec):
    with model.repeat.registered(model.repeat.LOCAL) as split:
        groups = list(report.masks(split))
    ds = model.repeat.data(root,name=model.repeat.LOCAL)
    rows,pairs = [],[]
    for case in model.cache.CASES:
        sample = model.cache.variant(ds,case,'local')
        onset = scoring.first_displaced(sample)
        values = predictions(sample,network,spec,case)
        for (method,policy,budget),out in values.items():
            keys = dict(cache=case,method=method,policy=policy,budget=budget)
            for group,mask in groups:
                if group!='all' and (case not in ('original','pair','deep') or budget!='strict'
                        or method not in ('broad','hard','consensus') or policy not in ('external','worst','matched')):
                    continue
                rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
            for ref,target in [('external',(method,'external')),('broad',('broad',policy))]:
                pairs.append(dict(**keys,reference=ref,**geometry.paired(out,values[(*target,budget)])))
        print(case,len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.context.MODEL)
    p.add_argument('--thresholds',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    network = model.context.validate(json.loads(a.model.read_text()))
    spec = model.validate(json.loads(a.thresholds.read_text()),network)
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,network,spec),strict=True):
        save(path,rows)
