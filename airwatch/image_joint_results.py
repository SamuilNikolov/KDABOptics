"""Paired comparison of one or two opportunities under a common history budget."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_joint as joint
from . import image_confirm_results as report
from .receiver_results import save

repeat = joint.model.timing.defense.repeat


def outcome(calls,logits,early,late,spec,group,budget,method):
    cut = spec['cuts'][group][budget][method]['cut']
    decisions = (joint.select(joint.margins(pair,early,late,budget,method),cut)
                 for pair in logits)
    return report.grade(calls,decisions)


def union(values,channels):
    a = [values[c] for c in channels]
    if any(v.ndim!=1 or v.dtype!=bool or v.shape!=a[0].shape for v in a):
        raise ValueError('unaligned controls')
    return np.logical_or.reduce(a)


def safety(controls,spec):
    rows = []
    for (group,budget,method),values in controls.items():
        ref = controls[group,budget,'immediate']
        for suite,channels in {**joint.SUITES,'all':report.CHANNELS}.items():
            a = union(values,channels)
            b = union(ref,channels)
            diff = (a.astype(int)-b.astype(int)).reshape(10,-1).mean(1)*100.
            rows.append(dict(group=group,budget=budget,method=method,challenge=suite,
                             calibration=spec['cuts'][group][budget][method]['count'],
                             n=len(a),false=int(a.sum()),added=int((a&~b).sum()),
                             lost=int((b&~a).sum()),pp=round(float(diff.mean()),5),
                             se=round(float(diff.std(ddof=1)/np.sqrt(10)),5)))
    return rows


def evaluate(root,spec):
    models = joint.model.band.load_models()
    early,late = joint.networks()
    ds = repeat.data(root,name=repeat.JOINT)
    with repeat.registered(repeat.JOINT) as split:
        groups = list(joint.model.band.sparse.report.masks(split))
    rows,pairs,controls = [],[],{}
    for channel in report.CHANNELS:
        tags = joint.model.timing.sample(ds,channel,joint.SALT)
        calls = joint.model.collect(ds,tags,models)
        logits = [joint.scores(a,early,late) for a in calls]
        for group in joint.SUITES:
            for budget in joint.BUDGETS:
                for method in joint.METHODS:
                    out,arms = outcome(calls,logits,early,late,spec,group,budget,method)
                    controls.setdefault((group,budget,method),{})[channel] = out['control']
                    if method=='immediate':
                        reference = out
                    keys = dict(channel=channel,group=group,budget=budget,method=method)
                    for name,mask in groups:
                        if name!='all' and (group!='expanded' or budget!='strict'
                                or channel!='mix05'):
                            continue
                        rows.append(dict(**keys,subset=name,**report.summarize(out,arms,mask)))
                    pairs.append(dict(**keys,**report.scoring.geometry.paired(out,reference)))
        print(channel,len(rows),flush=True)
    return rows,pairs,safety(controls,spec)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('controls',type=Path)
    p.add_argument('--model',type=Path,default=joint.MODEL)
    a = p.parse_args()
    targets = [v.resolve() for v in (a.out,a.pairs,a.controls)]
    if len(set(targets))!=3 or any(v.exists() for v in targets):
        p.error('choose three fresh paths')
    spec = joint.validate(json.loads(a.model.read_text()))
    for path,rows in zip(targets,evaluate(a.root,spec),strict=True):
        save(path,rows)
