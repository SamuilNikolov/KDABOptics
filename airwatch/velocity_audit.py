"""Score causal motion estimates after replay. Simulator poses enter only the evaluator."""
import argparse
from collections import Counter,defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from . import native_pair_audit as native
from . import optical_velocity as velocity
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .weather_fleet import measure

STATES = ('miss','no_visual_pose','no_intersection','warmup','scatter','implausible','accepted')


def infer(frames):
    estimates = {}
    costs = defaultdict(list)
    engines = {s:velocity.Velocity(s) for s in velocity.SOURCES}
    for row in frames:
        for s,engine in engines.items():
            start = perf_counter()
            answers = engine.step(row['t'],row['observations'])
            costs[s].append((perf_counter()-start)*1000)
            estimates[row['frame'],s] = answers
    return estimates,costs


def reference(scene,frames):
    rec,actor,gt = scene
    links = []
    _,projections = measure(scene,frames,links_out=links)
    assigned = {r['frame']:r['track'] for r in links if r['reference']==actor}
    if any((i,actor) not in projections for i in range(len(frames))):
        raise ValueError('expected all primary projections')
    state = gt[actor]['state']
    stamps = np.asarray(rec.scene)
    if len(state)!=len(frames) or len(stamps)!=len(frames) or np.any(np.diff(stamps)<=0):
        raise ValueError('expected consecutive unique exposures')
    rates = np.diff(state[:,:3],axis=0)/np.diff(stamps)[:,None]
    if not np.isfinite(rates).all():
        raise ValueError('invalid reference rates')
    return np.column_stack([np.linalg.norm(rates[:,:2],axis=1),rates[:,2]]),assigned


def evaluate(case,group):
    if set(group)!=set(native.ARMS):
        raise ValueError('incomplete native poses')
    clock = None
    predictions = {}
    costs = {}
    for arm,(scene,frames) in group.items():
        times = [(r['frame'],r['t']) for r in frames]
        if scene[1]!=case[0] or len(times)<2 or (clock is not None and times!=clock):
            raise ValueError('different actors or scene times')
        clock = times
        predictions[arm],costs[arm] = infer(frames)
    records = {}
    for arm,(scene,frames) in group.items():
        truth,tracks = reference(scene,frames)
        for s,w in product(velocity.SOURCES,velocity.WINDOWS):
            records[arm,s,w] = []
            for i,expected in enumerate(truth,1):
                if i not in tracks:
                    records[arm,s,w].append(('miss',None))
                    continue
                r = predictions[arm][i,s][tracks[i]][w]
                delta = (np.array([r['speed_mps'],r['climb_mps']])-expected
                         if 'speed_mps' in r else None)
                records[arm,s,w].append((r['status'],delta))
    return records,costs


def accuracy(errors):
    values = np.asarray(errors)
    result = dict(n=len(errors))
    for i,label in enumerate(('speed','climb')):
        for q in (50,95):
            result[f'{label}_abs{q}_mps'] = round(float(np.percentile(abs(values[:,i]),q)),5) if len(values) else None
        result[f'{label}_bias_mps'] = round(float(np.median(values[:,i])),5) if len(values) else None
    return result


def compare(clips):
    counts = defaultdict(Counter)
    samples,costs = defaultdict(list),defaultdict(list)
    seen = set()
    for case,group in clips:
        if case in seen:
            raise ValueError('duplicate trial')
        seen.add(case)
        actor,phase,coat = case
        results,latency = evaluate(case,group)
        for arm,values in latency.items():
            for source,ms in values.items():
                costs[arm,source].extend(ms)
        accepted = [{i for i,(status,_) in enumerate(data) if status=='accepted'} for data in results.values()]
        common = set.intersection(*accepted)
        for key,data in results.items():
            for scope in ((actor,phase,'all'),('all','all',coat),('all','all','all')):
                for i,(status,value) in enumerate(data):
                    counts[scope,key][status] += 1
                    if status=='accepted':
                        samples[scope,key,'accepted'].append(value)
                        if i in common:
                            samples[scope,key,'paired'].append(value)
                    elif value is not None:
                        samples[scope,key,'rejected'].append(value)
    if not seen:
        raise ValueError('no motion experiments')
    coverage,stats,speed = [],[],[]
    for (scope,key),totals in sorted(counts.items()):
        arm,source,window = key
        meta = dict(**native.metadata(scope,arm),source=source,window_s=window)
        if set(totals)-set(STATES):
            raise ValueError('unknown motion outcome')
        coverage.append(dict(**meta,exposures=sum(totals.values()),**{k:totals[k] for k in STATES}))
        for category in ('accepted','paired','rejected'):
            stats.append(dict(**meta,cohort=category,**accuracy(samples[scope,key,category])))
    for ((width,method),source),ms in sorted(costs.items()):
        speed.append(dict(width=width,method=method,source=source,frames=len(ms),
                          both_windows_ms50=round(float(np.median(ms)),5),
                          both_windows_ms95=round(float(np.percentile(ms,95)),5)))
    return dict(coverage=coverage,accuracy=stats,timing=speed)


def run(folder,dest):
    if dest.exists() or not (folder/'complete.json').is_file():
        raise ValueError('use a fresh destination and completed native replays')
    plan = native.bind(folder)
    result = compare(native.recordings(folder,plan))
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,rows in result.items():
            table(stage/(key+'.csv'),rows)
        code = (Path(__file__),Path(native.__file__),Path(velocity.__file__))
        write_once(stage/'receipt.json',dict(plan=identifier(plan),source=digest(folder/'complete.json'),
                   code={p.name:digest(p) for p in code},tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.source.isidentifier() or not args.name.isidentifier():
        parser.error('provide local experiment names')
    output = run(native.ROOT/args.source,native.ROOT/args.name)
    for row in output['accuracy']:
        if row['actor']==row['coat']=='all' and row['cohort']=='paired':
            print(*(row[k] for k in ('width','method','source','window_s','n','speed_abs50_mps','speed_abs95_mps',
                                      'climb_abs95_mps')))
