"""Test interval coverage on synthetic issued calls, including wrong associations."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_band as model
from . import image_geometry_trials as repeat
from . import image_bearing as optics
from .receiver_results import save

SALT = 889000
CHANNELS = (*model.SOURCES,'quarter','burst','large','yaw','reset')
ARMS = ('control','forward','backward')


def sample(ds,name,*,salt=SALT):
    lengths,ns,c,r = ds
    if name=='large':
        r = r.copy()
        r[:,15:19] *= 1.5
    if name=='yaw':
        c = c.copy()
        offsets = np.random.default_rng(salt).choice([-1.,1.],len(lengths))*np.deg2rad(.05)
        angles = np.repeat(offsets,lengths)
        for i in range(model.sparse.epoch.study.SLOTS):
            slot = c[:,2+5*i:5+5*i]
            slot[:] = optics.rotate(slot,angles)
    if name=='reset':
        r = r.copy()
        r[:,13] *= 2.
    source = dict(large='half',yaw='half',reset='jump').get(name,name)
    return (lengths,ns,c,r),model.sparse.channel((lengths,ns,c,r),source,salt=salt)


def summarize(calls,radii,mask,nominal):
    """Concatenate arms within a timing seed before computing block uncertainty."""
    def stack(field):
        return np.stack([v[field] for v in calls],axis=1)
    def blocks(v):
        return v.reshape(10,-1).sum(1)
    issued = stack('issued')&mask[:,None]
    verified = stack('verified')
    point = stack('point')
    truth = stack('truth')
    correct = verified&(abs(point-truth)<=radii)
    reference = verified&(abs(point-truth)<=nominal)
    clear = issued&(abs(point)-radii>10.)
    row = dict(n=int(mask.sum()),alerts=int(issued.sum()),unverified=int((issued&~verified).sum()),
               covered=int((issued&correct).sum()),clear=int(clear.sum()),
               clear_covered=int((clear&correct).sum()))
    for label,use in [('coverage',issued),('clear_coverage',clear)]:
        row[label+'_pct'],row[label+'_se'] = model.sparse.report.ratio(blocks(use&correct),blocks(use))
    gain = blocks(issued&correct&~reference)
    loss = blocks(issued&reference&~correct)
    row['coverage_added'] = int(gain.sum())
    row['coverage_lost'] = int(loss.sum())
    row['coverage_pp'],row['coverage_delta_se'] = model.sparse.report.ratio(gain-loss,blocks(issued))
    selected = radii[issued]
    row['mean_radius_m'] = round(float(selected.mean()),4) if len(selected) else ''
    row['p90_radius_m'] = round(float(np.percentile(selected,90)),4) if len(selected) else ''
    for i,key in enumerate(ARMS):
        row[key] = int(issued[:,i].sum())
        row[key+'_clear'] = int(clear[:,i].sum())
        if i:
            sign = model.sparse.epoch.SIGNS[i]
            valid = verified[:,i]&(sign*point[:,i]>10.)&(sign*truth[:,i]>10.)&~issued[:,0]
            row[key+'_supported'] = int((issued[:,i]&valid).sum())
            row[key+'_retained'] = int((clear[:,i]&valid).sum())
    return row


def evaluate(root,spec):
    models = model.load_models()
    ds = repeat.data(root,name=repeat.BAND)
    with repeat.registered(repeat.BAND) as split:
        groups = list(model.sparse.report.masks(split))
    rows = []
    for name in CHANNELS:
        calls = model.first(*sample(ds,name),models)
        x = np.concatenate([a['x'] for a in calls])
        radii = {(s,p):r.reshape(3,-1).T for s,p,r in model.bands(x,spec)}
        for (scale,policy),radius in radii.items():
            for group,mask in groups:
                if group not in ('all','A320neo','DA62') and name not in ('complete','half','jump'):
                    continue
                row = summarize(calls,radius,mask,radii[scale,'normal'])
                rows.append(dict(channel=name,scale=scale,policy=policy,subset=group,**row))
        print(name,len(rows),flush=True)
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh output')
    spec = model.validate(json.loads(a.model.read_text()))
    save(a.out,evaluate(a.root,spec))
