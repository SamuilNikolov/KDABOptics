"""Run one bounded lane of paired absolute and changing optical depth estimates."""
import argparse
from datetime import datetime
import math
from pathlib import Path

from flight import Fleet
from . import local_replay, span_component_campaign as prior
from .depth_change import COUNT, SIDE, METHODS, BOUNDS, FRACTIONS
from .depth_change_trial import CASES, CONTROLS, SHARED, block
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier
from .step_replay import verified_clip

NAMES = dict(cadence='Components863',native='Components864')


def design(source,root):
    base,tasks,old = prior.design(source,root)
    folder = root/NAMES[source]
    if read(folder/'plan.json')!=base:
        raise ValueError('different prior')
    refs = {}
    for spec,rows in local_replay.collect(folder,tasks,lambda s,r:prior.validate(s,r,old)):
        refs[identifier(spec)] = {r['case']:identifier([r['status'],r['span']]) for r in rows
                                  if r['case'] in SHARED}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in (
        'depth_change_campaign','depth_change_trial','depth_change','cadence_campaign',
        'integrity','local_replay','step_replay')}
    plan = dict(experiment='depth868' if source=='cadence' else 'depth869',
                split='development',source=source,cases={k:list(v) for k,v in CASES.items()},
                controls=CONTROLS,shared=list(SHARED),methods=list(METHODS),bounds=list(BOUNDS),
                fractions=list(FRACTIONS),count=COUNT,side=SIDE,prior=identifier(base),
                arms=base['arms'],clips=base['clips'],tasks=identifier(tasks),refs=identifier(refs),
                code=code,endpoint=73)
    return plan,tasks,refs


def validate(spec,rows,refs):
    if [r['case'] for r in rows]!=list(CASES):
        raise ValueError('unexpected intervention')
    previous = refs[identifier(spec)]
    for r in rows:
        if r['case'] in SHARED and r['prior']!=previous[r['case']]:
            raise ValueError('changed endpoint or optical support')
        link,a,truth,t = r['link'],r['result'],r['reference'],r['decision_s']
        ok = a['status']=='estimated'
        if (link not in ('unavailable','verified','unknown','wrong') or ok!=(link!='unavailable')
                or (truth is not None)!=(link=='verified') or ok!=(t is not None)
                or ok!=(a.get('estimates') is not None)):
            raise ValueError('inconsistent link')
        if not ok:
            continue
        times = a['stamps_s']
        j = a['split']
        estimates = a['estimates']
        if (not 15.6<=t<16. or a['samples']!=COUNT or abs(a['duration_s']-12.8)>.1
                or sorted(set(times))!=times or not 17<=j<=SIDE or not 17<=len(times)-j<=SIDE
                or set(estimates)!=set(METHODS)
                or truth and (set(truth)!=set(METHODS) or not all(math.isfinite(v) for v in truth.values()))):
            raise ValueError('invalid measurement support')
        for name,m in estimates.items():
            k = m['anchor_weight']
            if (not all(math.isfinite(v) for v in m.values()) or not m['scale_m']>0 or m['noise_m']<0
                    or m['clock_mps']!=100.*(1.+k) or k<0 or name=='absolute' and k!=0.
                    or name=='difference' and k!=1. or name=='ratio' and k<=0.):
                raise ValueError('invalid scale model')


def run(source,root,folder,until):
    plan,tasks,refs = design(source,root)
    fleet = Fleet()
    def measure(spec):
        clip = verified_clip(root/prior.SOURCES[source],spec['clip'])
        return list(block(fleet,clip,spec,source))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=NAMES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.root,a.folder,a.until)
