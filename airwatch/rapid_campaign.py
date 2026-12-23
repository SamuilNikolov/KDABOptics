"""Replay recent roughness rules against verified whole circuits and recorded passes."""
import argparse
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay, startup_campaign as control, recorded_startup_campaign as camera
from .rapid_scale import Rapid, METHODS, project
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier

SOURCES = ('controls','recorded')
FIELDS = ('packets','opportunities','measured','active','episodes','clusters')


def design(source, root):
    if source=='controls':
        path = root/'Startup853'
        base = control.protocol(Fleet(),20)
        tasks = list(control.schedule(base))
        def check(s,r):
            control.validate(s,r,base['periods'])
    elif source=='recorded':
        path = root/'RecordedStartup854'
        base,tasks,old = camera.design(root/'Cadence836',root/'RecordedRegion848')
        if any(digest(root/'Cadence836'/(k+'.json'))!=v for k,v in base['clips'].items()):
            raise ValueError('different optical inputs')
        def check(s,r):
            camera.validate(s,r,old[identifier(s)])
    else:
        raise ValueError('unknown experiment')
    if read(path/'plan.json')!=base:
        raise ValueError('different startup baseline')
    refs = {identifier(s):r for s,r in local_replay.collect(path,tasks,check)}
    code = {n:digest(PROJECT/'airwatch'/(n+'.py')) for n in
            ('rapid_scale','rapid_campaign','prior_scatter','transverse_region','startup_campaign',
             'recorded_startup_campaign','startup_region','displacement','local_replay')}
    return dict(experiment='rapid858' if source=='controls' else 'rapid859',source=source,
                methods=list(METHODS),baseline=identifier(base),references=identifier(refs),
                tasks=identifier(tasks),split='development',code=code),tasks,refs


def controls(stream):
    monitor = Rapid()
    stats = {m:Counter() for m in METHODS}
    last = {}
    n = opportunities = 0
    for p in stream:
        n += 1
        row = monitor.push(p)
        if row is None:
            continue
        opportunities += 1
        for k,a in stats.items():
            if row['factors'][k] is None:
                continue
            a['measured'] += 1
            votes = row['votes'][k]
            a['active'] += votes>=2
            if votes==2:
                a['episodes'] += 1
                a['clusters'] += p.available-last.get(k,-1.e6)>10.
                last[k] = p.available
    for k,a in stats.items():
        yield dict(policy=k,packets=n,opportunities=opportunities,
                   **{f:a[f] for f in FIELDS[2:]})


def recorded(fleet, clip, name, seed):
    state = camera.signals(fleet,clip,5,int(identifier([name,seed,5,'cadence836'])[:12],16))
    for case in camera.CASES:
        feed,delta = camera.recorded_feed(state,case,(-1)**seed)
        monitor = Rapid()
        history = [(p,monitor.push(p)) for p in camera.aligned(clip['optical'],feed,5)]
        truth = camera.reference(state,delta,case)
        for m in METHODS:
            measures = [(p,project(p,r,m)) for p,r in history]
            yield dict(case=case,method=m,**camera.score(clip,state,truth,measures))


def validate(source,spec,rows,refs):
    original = refs[identifier(spec)]
    if source=='controls':
        if [r['policy'] for r in rows]!=list(METHODS):
            raise ValueError('incomplete methods')
        for i,r in enumerate(rows):
            if (i<2 and any(r[k]!=original[i][k] for k in FIELDS)
                    or r['packets']!=original[0]['packets'] or r['opportunities']!=original[0]['opportunities']
                    or not 0<=r['clusters']<=r['episodes']<=r['active']<=r['measured']<=r['opportunities']
                    or i!=1 and r['measured']!=r['opportunities']
                    or bool(r['episodes'])!=bool(r['active']) or bool(r['episodes'])!=bool(r['clusters'])
                    or r['active']>rows[0]['active']):
                raise ValueError('baseline or control counts changed')
        if not rows[5]['active']<=rows[4]['active']<=min(rows[2]['active'],rows[3]['active']):
            raise ValueError('stronger threshold increased active count')
        return
    if [(r['case'],r['method']) for r in rows]!=list(product(camera.CASES,METHODS)):
        raise ValueError('incomplete recorded comparison')
    ref = {(r['case'],r['method']):r for r in original}
    for r in rows:
        c,m = r['case'],r['method']
        b = ref[c,'nominal']
        if m in METHODS[:2] and r!=ref[c,m]:
            raise ValueError('changed recorded baseline')
        if m!='roughness' and (any(r['counts'].get(k,0)!=b['counts'].get(k,0) for k in camera.baseline.STATES)
                or any(r[k]!=b[k] for k in ('late_n','late_truth_m','late_error_m'))
                or r['counts'].get('uncovered',0)>b['counts'].get('uncovered',0)
                or r['early'] and not b['early'] or r['raw_s'] is not None and
                (b['raw_s'] is None or b['raw_s']>r['raw_s'])):
            raise ValueError('changed recorded exposure or timing')
    remap = dict(zip(METHODS[2:],camera.baseline.METHODS,strict=True))
    camera.baseline.validate(spec,[dict(r,method=remap[r['method']]) for r in rows if r['method'] in remap])


def run(source, root, folder, until):
    plan,tasks,refs = design(source,root)
    fleet = Fleet()
    def evaluate(s):
        if source=='controls':
            return list(controls(control.packets(fleet,**s)))
        clip = camera.verified_clip(root/'Cadence836',s['clip'])
        return list(recorded(fleet,clip,s['clip'],s['seed']))
    return local_replay.run(folder,until,plan,tasks,evaluate,lambda s,r:validate(source,s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=SOURCES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.root,a.folder,a.until)
