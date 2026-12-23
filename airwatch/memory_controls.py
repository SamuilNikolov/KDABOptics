"""Evaluate delayed roughness-ratio compensation on full uninterrupted and broken circuits."""
import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay, rapid_campaign as previous
from .memory_scale import Monitor, METHODS, MARGINS, GATES, ADAPTIVE, LAG, HISTORY, DELAY
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier


def design(root):
    plan,tasks,refs = previous.design('controls',root)
    folder = root/'Rapid858'
    if read(folder/'plan.json')!=plan:
        raise ValueError('different rapid replay')
    def check(s,r):
        previous.validate('controls',s,r,refs)
    original = {identifier(s):[a for a in r if a['policy'] in METHODS]
                for s,r in local_replay.collect(folder,tasks,check)}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('memory_controls','memory_scale','startup_controls','local_replay','prior_scatter')}
    return dict(experiment='memory870',split='development',prior=identifier(plan),tasks=identifier(tasks),
                references=identifier(original),code=code,methods=list(METHODS),margins=MARGINS,
                gates=GATES,lag=LAG,history=HISTORY,delay=DELAY),tasks,original


def evaluate(stream):
    engine = Monitor()
    stats = {m:Counter() for m in METHODS}
    n = available = 0
    last = {}
    for packet in stream:
        n += 1
        row = engine.push(packet)
        if row is None:
            continue
        available += 1
        for k,a in stats.items():
            votes = row['votes'][k]
            a['active'] += votes>=2
            if votes==2:
                a['episodes'] += 1
                a['clusters'] += packet.available-last.get(k,-1.e6)>10.
                last[k] = packet.available
            if k in ADAPTIVE:
                a['calibrated'] += row['memory_ratio'] is not None
                a['relaxed'] += row['factors'][k]<row['factors']['peak']
                a['added'] += votes>=2 and row['votes']['peak']<2
    for k,a in stats.items():
        result = dict(policy=k,packets=n,opportunities=available,measured=available,
                      active=a['active'],episodes=a['episodes'],clusters=a['clusters'])
        if k in ADAPTIVE:
            result.update(calibrated=a['calibrated'],relaxed=a['relaxed'],added=a['added'])
        yield result


def validate(spec,rows,ref):
    if [r['policy'] for r in rows]!=list(METHODS) or rows[:3]!=ref[identifier(spec)]:
        raise ValueError('changed baseline exposure')
    nominal,_,peak = rows[:3]
    prev = None
    for a in rows[3:]:
        if a['policy']=='screened':
            prev = None
        if (any(a[k]!=peak[k] for k in ('packets','opportunities','measured'))
                or not 0<=a['clusters']<=a['episodes']<=a['active']<=nominal['active']
                or bool(a['clusters'])!=bool(a['active'])
                or not 0<=a['relaxed']<=a['calibrated']<=a['measured']
                or not 0<=a['active']-peak['active']==a['added']<=2*a['relaxed']
                or prev and (a['calibrated']!=prev['calibrated'] or a['relaxed']>prev['relaxed']
                             or a['active']>prev['active'])):
            raise ValueError('inconsistent control treatment')
        prev = a


def run(root,folder,until):
    plan,tasks,ref = design(root)
    fleet = Fleet()
    def compute(spec):
        return list(evaluate(previous.control.packets(fleet,**spec)))
    return local_replay.run(folder,until,plan,tasks,compute,lambda s,r:validate(s,r,ref))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
