"""Audit all saved tracks against all projected aircraft, including secondary traffic."""
import argparse
import csv
from collections import Counter
from functools import lru_cache

import numpy as np
from scipy.optimize import linear_sum_assignment

from .recordings import STORE,WORK,MODELS,Recording,read,evaluation_labels
from .score import table


@lru_cache(maxsize=len(MODELS))
def hull(name):
    from passage_fit import envelope
    return envelope(name)


def matches(cost,limit=.25):
    if not cost.size:
        return {}
    # Use hard gates before assignment. Each rendered airframe may explain one observation.
    a,b = linear_sum_assignment(np.where(cost<limit,cost,1e5))
    return {i:j for i,j in zip(a,b) if cost[i,j]<limit}


def reference_scene(path):
    """Prepare the offline reference fleet once for matched replay comparisons."""
    from flight import Fleet
    rec = Recording(path)
    target = read(path/'trial.json')['actor']
    fleet = Fleet().at(rec.scene)
    gt = {k:evaluation_labels(rec,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
    return rec,target,gt


def audit(path,rows,*,projected=None):
    return associate(*reference_scene(path),rows,projected=projected)


def associate(rec,target,gt,rows,*,projected=None):
    seen = Counter()
    details = []
    prev = {}
    for r in rows:
        i = r['frame']
        obs = r['observations']
        names = [k for k in MODELS if gt[k]['visible'][i]]
        if projected is not None:
            # Geometric inclusion only. This cannot establish visibility through occlusion.
            projected.update({(i,k):float(gt[k]['size'][i,0]) for k in names})
        partial = [k for k in MODELS if gt[k]['partial'][i] and k not in names]
        cost = np.empty((len(obs),len(names)))
        for j,o in enumerate(obs):
            for a,name in enumerate(names):
                cost[j,a] = np.linalg.norm(gt[name]['center'][i]-o['center_px'])/gt[name]['size'][i,0]
        links = matches(cost)
        seen['observations']+=len(obs)
        for j,o in enumerate(obs):
            track = o['track']
            key = names[links[j]] if j in links else None
            reason = 'target' if key==target else 'secondary' if key else 'unexplained'
            if key is None:
                if len(names) and min(cost[j])<.25:
                    reason = 'duplicate'
                elif any(np.linalg.norm(gt[k]['center'][i]-o['center_px'])/gt[k]['size'][i,0]<.6
                         for k in partial):
                    reason = 'edge'
            seen[reason]+=1
            if key is not None:
                if track in prev and prev[track]!=key:
                    seen['identity_changes']+=1
                prev[track] = key
            if o['model']:
                seen[reason+'_calls']+=1
                seen[reason+'_correct']+=int(key==o['model'])
            details.append(dict(clip=rec.path.parent.name+'/'+rec.path.name,frame=i,track=track,
                                reference=key,match=reason,visual=o['visual_model'],prediction=o['model'],
                                x=o['center_px'][0],y=o['center_px'][1],width=o['width_px']))
    out = dict(clip=rec.path.parent.name+'/'+rec.path.name,actor=target,n=len(rows))
    for key in ('observations','target','secondary','duplicate','edge','unexplained','identity_changes'):
        out[key]=seen[key]
        if key not in ('observations','identity_changes'):
            out[key+'_calls']=seen[key+'_calls']
            if key in ('target','secondary'):
                out[key+'_correct']=seen[key+'_correct']
    return out,details


def run(directory):
    summaries,details = [],[]
    with (directory/'summary.csv').open(encoding='utf8') as f:
        for clip in csv.DictReader(f):
            key = clip['clip'].replace('/','_')
            report,frames = audit(STORE/clip['clip'],read(directory/(key+'.json')))
            print(report['clip'],report['target'],report['secondary'],report['unexplained'],flush=True)
            summaries.append(report)
            details.extend(frames)
    table(directory/'tracks.csv',summaries)
    table(directory/'associations.csv',details)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',required=True)
    args = p.parse_args()
    run(WORK/args.name)
