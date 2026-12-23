"""False responses on full paired circuits, preserving Persistent873 optical support."""
import argparse
from datetime import datetime
from pathlib import Path

import numpy as np

from flight import Fleet
from . import local_replay,persistent_campaign as prior
from .joint_change import CHANNELS,FLOOR,KEEP,POLICIES,run as compare
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .stress_noise import circuit

SUBSETS = [('floor',m) for m in POLICIES if m!='peak']+[
    ('floor','peak'),('change5','change4'),('joint5','joint4'),('joint4','joint_soft')]


def design(root):
    plan,tasks,refs = prior.design(root)
    folder = root/'Persistent873'
    if read(folder/'plan.json')!=plan:
        raise ValueError('different long-noise controls')
    old = {identifier(s):r[1] for s,r in
           local_replay.collect(folder,tasks,lambda s,r:prior.validate(s,r,refs))}
    files = ('joint_controls','joint_change','joint_observer','dose_grid','step_evidence',
             'stress_noise','startup_controls','local_replay')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(experiment='joint875',split='development',prior=identifier(plan),
                references=identifier(old),tasks=identifier(tasks),code=code,
                channels={k:list(v) for k,v in CHANNELS.items()},floor=list(FLOOR),keep=KEEP),tasks,old


def contiguous(packets):
    """Group valid optical samples. The circuit generator uses one fixed optical center."""
    left = None
    previous = None
    for i,p in enumerate(packets):
        o = p.observation
        key = (p.epoch,o['track'],tuple(o['eye_enu'])) if o is not None and p.point is not None else None
        if left is not None and (key!=previous or p.stamp-packets[i-1].stamp>.3+1.e-7):
            yield left,i
            left = None
        if key is not None and left is None:
            left = i
        previous = key
    if left is not None:
        yield left,len(packets)


def replay(packets):
    n = len(packets)
    eligible = np.zeros(n,bool)
    answers = {m:np.zeros(n,bool) for m in POLICIES}
    for start,end in contiguous(packets):
        # Up to 60 delayed roughness values plus lag, eight jump
        # confirmations and peak decay all fit in this overlap.
        for j in range(start,end,416):
            a,b = max(start,j-96),min(end,j+416)
            if b-a<6:
                continue
            block = packets[a:b]
            t = np.array([p.stamp for p in block])
            rays = np.array([p.observation['ray_enu'] for p in block])
            points = np.array([p.point for p in block])-block[0].observation['eye_enu']
            obs,active = compare(t,rays,points[None,:,:])
            eligible[j:b] = obs['valid'][j-a:]
            for m,v in active.items():
                answers[m][j:b] = v[0,j-a:]
    return eligible,answers


def evaluate(stream):
    packets = list(stream)
    ready,results = replay(packets)
    available = np.array([p.available for p in packets])
    for m,active in results.items():
        starts = available[active & ~np.r_[False,active[:-1]]]
        yield dict(policy=m,packets=len(packets),opportunities=int(ready.sum()),measured=int(ready.sum()),
                   active=int(active.sum()),episodes=len(starts),
                   clusters=int((np.diff(starts,prepend=-1.e6)>10.).sum()))


def validate(spec,rows,refs):
    if [r['policy'] for r in rows]!=list(POLICIES) or rows[0]!=refs[identifier(spec)]:
        raise ValueError('changed Peak baseline or policy inventory')
    counts = {}
    for r in rows:
        if (any(r[k]!=rows[0][k] for k in ('packets','measured','opportunities'))
                or not 0<=r['clusters']<=r['episodes']<=r['active']<=r['measured']<=r['packets']
                or bool(r['clusters'])!=bool(r['active'])):
            raise ValueError('invalid exposure or false responses')
        counts[r['policy']] = r['active']
    if any(counts[k]>counts[v] for k,v in SUBSETS):
        raise ValueError('decision sets not nested')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,
           lambda s:list(evaluate(circuit(fleet,**s))),lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
