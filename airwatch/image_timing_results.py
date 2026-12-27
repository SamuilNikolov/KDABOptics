"""Compare first-call screens on unknown timing substitutions and clock jumps."""
import argparse
import json
from pathlib import Path

from . import image_timing as model
from . import image_cache_results as scoring
from .receiver_results import save


def outcomes(calls,spec,baseline):
    def apply(score,cut):
        arms = []
        for a,z in zip(calls,score,strict=True):
            keep = a['issued']&(z>cut)
            arms.append(dict(a,issued=keep,verified=a['verified']&keep))
        return model.band.sparse.report.outcomes(arms)
    scores = [model.scores(a['x'],a['evidence'],spec['weights']) for a in calls]
    old = [model.defense.scores(a['x'],a['evidence'][:,:6],baseline['weights'])['learned']
           for a in calls]
    result = {}
    for budget in model.defense.BUDGETS:
        result['previous',budget] = apply(old,baseline['cuts']['external']['learned'][budget])
        for method in model.METHODS:
            result[method,budget] = apply([v[method] for v in scores],spec['cuts'][method][budget])
    return result


def evaluate(root,spec):
    baseline = model.defense.validate(json.loads(model.defense.MODEL.read_text()))
    models = model.band.load_models()
    repeat = model.defense.repeat
    ds = repeat.data(root,name=repeat.TIMING)
    with repeat.registered(repeat.TIMING) as split:
        groups = list(model.band.sparse.report.masks(split))
    onset = scoring.first_displaced(ds)
    rows,pairs = [],[]
    for name in model.CHANNELS:
        tags = model.sample(ds,name,model.SALT)
        calls = model.candidates(ds,tags,models)
        values = outcomes(calls,spec,baseline)
        for (method,budget),out in values.items():
            keys = dict(channel=name,method=method,budget=budget)
            for group,mask in groups:
                if group not in ('all','A320neo','DA62') and (
                        name not in ('clean','mix05','burst','age20','noisy_reset')
                        or budget!='strict'):
                    continue
                rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
            for ref in ('previous','motion'):
                pairs.append(dict(**keys,ref=ref,**scoring.geometry.paired(out,values[ref,budget])))
        print(name,len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('choose fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,spec),strict=True):
        save(path,rows)
