"""Immediate alerts, delayed verification and one additional opportunity to confirm."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_confirm as model
from . import image_cache_results as scoring
from .receiver_results import save

CHANNELS = ('clean','mix01','mix05','mix20','burst','switch','age10','age30','reset','noisy_reset','extreme')
POLICIES = ('direct','repeat','linear','network','accurate','rescue','reserve')


def select(a,early,late,budget,policy):
    first = a['issued']&(model.immediate(a['x'],early)>early['cuts']['network'][budget])
    later = model.scores(model.joint(a),late['weights'])
    if policy=='direct':
        return first,np.zeros_like(first)
    if policy=='repeat':
        # Require another same-direction camera residual and little motion reversal.
        extra = a['extra']
        keep = a['available']&(extra[:,4]>.25)&(abs(extra[:,7])<2.)
        return np.zeros_like(first),keep
    if policy in model.METHODS:
        keep = a['available']&(later[policy]>late['cuts'][policy][budget])
        return np.zeros_like(first),keep
    if policy in ('rescue','reserve'):
        key = 'network' if policy=='rescue' else 'accurate'
        keep = a['available']&(later[key]>late['cuts'][key][budget])
        return first,~first&keep
    raise ValueError('unknown confirmation strategy')


def outcome(calls,early,late,budget,policy):
    return grade(calls,(select(a,early,late,budget,policy) for a in calls))


def grade(calls,decisions):
    arms = []
    for a,(now,wait) in zip(calls,decisions,strict=True):
        keep = now|wait
        verified = a['verified']&(now|(wait&a['next_verified']))
        arms.append(dict(a,issued=keep,verified=verified,delayed=wait))
    # Scoring refers to the initial candidate position and epoch even for a delayed decision.
    out = model.band.sparse.report.outcomes(arms)
    return out,arms


def summarize(out,arms,mask):
    row = model.band.sparse.report.summarize(out,mask)
    for k,a in zip(('control','forward','backward'),arms,strict=True):
        row[k+'_delayed'] = int((mask&a['delayed']).sum())
        if k!='control':
            use = out[k]['supported']&mask
            row[k+'_late_supported'] = int((use&a['delayed']).sum())
            delay = np.where(a['delayed'],a['wait'],0.)
            row[k+'_wait_s'] = round(float(delay[use].mean()),4) if use.any() else ''
    return row


def evaluate(root,spec):
    early = model.timing.validate(json.loads(model.timing.MODEL.read_text()))
    models = model.band.load_models()
    repeat = model.timing.defense.repeat
    ds = repeat.data(root,name=repeat.CONFIRM)
    with repeat.registered(repeat.CONFIRM) as split:
        groups = list(model.band.sparse.report.masks(split))
    rows,pairs = [],[]
    for channel in CHANNELS:
        tags = model.timing.sample(ds,channel,model.SALT)
        calls = model.collect(ds,tags,models)
        for budget in model.timing.defense.BUDGETS:
            for policy in POLICIES:
                out,arms = outcome(calls,early,spec,budget,policy)
                if policy=='direct':
                    reference = out
                keys = dict(channel=channel,policy=policy,budget=budget)
                for group,mask in groups:
                    if group not in ('all','DA62','A320neo') and (channel not in ('mix05','clean','burst')
                            or budget!='strict'):
                        continue
                    rows.append(dict(**keys,subset=group,**summarize(out,arms,mask)))
                pairs.append(dict(**keys,**scoring.geometry.paired(out,reference)))
        print(channel,len(rows),flush=True)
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
