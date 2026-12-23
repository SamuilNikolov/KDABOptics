"""Replay provisional threshold choices on exactly the RecordedRegion848 inputs."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay,recorded_region_campaign as baseline
from .cadence_campaign import signals
from .clock_recorded import CASES,HZ,recorded_feed
from .gap_evidence import aligned
from .recorded_region import reference,score
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .startup_region import POLICIES,Startup,project
from .step_replay import verified_clip


def design(source,original):
    plan = read(original/'plan.json')
    if baseline.protocol(source,12)!=plan:
        raise ValueError('expected exact recorded region baseline')
    tasks = list(baseline.schedule(plan))
    refs = {identifier(s):rows for s,rows in local_replay.collect(original,tasks,baseline.validate)}
    files = ('recorded_startup_campaign','startup_region','displacement')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return (dict(experiment='recorded_startup854',split='development',source=plan['source'],hz=HZ,
                 baseline=identifier(plan),references=identifier(refs),clips=plan['clips'],code=code,
                 repeats=12,methods=list(POLICIES),cases=list(CASES),bound=.25,multiplier=4.),tasks,refs)


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    for case in CASES:
        feed,delta = recorded_feed(state,case,(-1)**seed)
        monitor = Startup()
        history = [(p,monitor.push(p)) for p in aligned(clip['optical'],feed,HZ)]
        truth = reference(state,delta,case)
        for method in POLICIES:
            measures = [(p,project(p,r,method)) for p,r in history]
            result = score(clip,state,truth,measures)
            yield dict(case=case,method=method,**result)


def validate(spec,rows,refs):
    if [(r['case'],r['method']) for r in rows]!=list(product(CASES,POLICIES)):
        raise ValueError('incomplete startup comparison')
    original = {(r['case'],r['method']):r for r in refs}
    for r in rows:
        c,m = r['case'],r['method']
        if m in baseline.METHODS and r!=original[c,m]:
            raise ValueError('startup comparison changed baseline')
        if m in POLICIES[3:]:
            ref = original[c,'nominal']
            if (any(r['counts'].get(k,0)!=ref['counts'].get(k,0) for k in baseline.STATES)
                    or any(r[k]!=ref[k] for k in ('late_n','late_truth_m','late_error_m'))
                    or r['counts'].get('uncovered',0)>ref['counts'].get('uncovered',0)):
                raise ValueError('changed startup exposure or truth')
    # Use the frozen checker with the four replacement policies in its
    # four method slots, preserving every timing and attribution constraint.
    candidates = {(r['case'],r['method']):r for r in rows}
    substituted = [dict(candidates[c,m],method=old) for c in CASES
                   for old,m in zip(baseline.METHODS,POLICIES[3:],strict=True)]
    baseline.validate(spec,substituted)
    for c in CASES:
        prev = candidates[c,'nominal']
        for m in POLICIES[3:]:
            now = candidates[c,m]
            if (now['early'] and not prev['early'] or now['raw_s'] is not None and
                    (prev['raw_s'] is None or prev['raw_s']>now['raw_s'])):
                raise ValueError('stronger threshold advanced a response')
            prev = now


def run(source,original,folder,until):
    if folder.resolve() in (source.resolve(),original.resolve()):
        raise ValueError('choose another folder')
    plan,tasks,refs = design(source,original)
    fleet = Fleet()
    def measure(s):
        name = s['clip']
        return list(block(fleet,verified_clip(source,name),name,s['seed']))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs[identifier(s)]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('original',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    run(args.source,args.original,args.folder,args.until)
