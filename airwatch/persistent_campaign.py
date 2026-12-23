"""Compare longer directional evidence against existing circuits and joint stress cases."""
import argparse
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay, memory_controls as prior
from .persistent_support import Observer, POLICIES
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier
from .stress_noise import STRESS, circuit


def design(root):
    base,tasks,refs = prior.design(root)
    folder = root/'Memory870'
    if read(folder/'plan.json')!=base:
        raise ValueError('changed support study')
    original = {identifier(s):r[1:3] for s,r in
                local_replay.collect(folder,tasks,lambda s,r:prior.validate(s,r,refs))}
    tasks = tasks+[dict(actor=a,seed=i,condition=c) for i,a,c in
                   product(range(20),sorted(Fleet().info),STRESS)]
    files = ('persistent_campaign','persistent_support','stress_noise','memory_scale',
             'rapid_scale','startup_controls','transverse_region','local_replay')
    code = {n:digest(PROJECT/'airwatch'/(n+'.py')) for n in files}
    return dict(experiment='persistent873',split='development',prior=identifier(base),
                references=identifier(original),tasks=identifier(tasks),code=code,
                stress={k:list(v) for k,v in STRESS.items()},
                policies={k:list(v) for k,v in POLICIES.items()}),tasks,original


def evaluate(stream):
    monitor = Observer()
    stats = {m:Counter() for m in POLICIES}
    last = {}
    previous = {}
    n = ready = 0
    for p in stream:
        n += 1
        row,votes = monitor.push(p)
        if row is not None:
            ready += 1
        for m,active in votes.items():
            if active:
                counts = stats[m]
                counts['active'] += 1
                if not previous.get(m):
                    counts['episodes'] += 1
                    counts['clusters'] += p.available-last.get(m,-1.e6)>10.
                    last[m] = p.available
        previous = votes
    for k,a in stats.items():
        yield dict(policy=k,packets=n,opportunities=ready,measured=ready,
                   active=a['active'],episodes=a['episodes'],clusters=a['clusters'])


def validate(spec,rows,refs):
    if [r['policy'] for r in rows]!=list(POLICIES):
        raise ValueError('policy inventory')
    if spec['condition'] not in STRESS and rows[:2]!=refs[identifier(spec)]:
        raise ValueError('changed Peak or Fast baseline')
    peak = rows[1]
    n = peak['packets']
    for i,r in enumerate(rows):
        if (not n>0 or r['packets']!=n or r['measured']!=peak['measured']
                or r['opportunities']!=r['measured']
                or not 0<=r['clusters']<=r['episodes']<=r['active']<=r['measured']<=n
                or bool(r['active'])!=bool(r['clusters']) or r['active']<peak['active']
                or spec['condition'] in STRESS and r['measured']!=n-5):
            raise ValueError('changed count or denominator')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    def compute(spec):
        return list(evaluate(circuit(fleet,**spec)))
    return local_replay.run(folder,until,plan,tasks,compute,lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
