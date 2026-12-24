"""Paired receiver-clock experiments with an optical counterfactual at each size."""
import argparse
from collections import defaultdict
from dataclasses import replace
import gzip
import json
from pathlib import Path
from statistics import median

import numpy as np

from flight import Fleet
from .freshness_trials import SharedCamera,draw,score,timeline
from .image_trials import perturb
from .ray_change import RayChange,GATES,LEVELS
from .receiver_trials import variants,retime
from .receiver_results import save
from .sequence_data import names
from .transfer_eval import paired

SIZES = (15,25,40)
CASES = ('stable','step','recovery','shared','burst')


def detect(scene,packets,start,distance,frames):
    camera = SharedCamera()
    stream = iter(sorted(frames,key=lambda e:e[0]))
    frame = next(stream,None)
    monitor = RayChange()
    first = {}
    for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(stream,None)
        camera.cache.clear()
        fix,points = packets[i]
        point = tuple(v+distance*(x-v)/25. for x,v in zip(points[25],points[0],strict=True))
        row = monitor.push(replace(fix,point=point),camera,now)
        if ('level' in row['candidates'].get('4.4',{}))!=row['image_checked']:
            raise ValueError('baseline mismatch')
        verified = None
        for z,tests in row['candidates'].items():
            for gate,value in tests.items():
                key = z+'_'+gate
                if key in first:
                    continue
                if gate!='motion' and verified is None:
                    event = dict(row,t=scene[2][0]['t']+7.,alert=True)
                    verified = score(scene,[event],'clean',0)['identity']=='verified'
                first[key] = [bool(scene[7][i]<start),gate=='motion' or verified,
                              float(value),float(now-start)]
    return first


def trial(scene,name,seed):
    end = scene[2][0]['t']+16.
    frames = {}
    # Cross sizes with all three relative onset offsets every nine seeds.
    size = SIZES[seed%3]
    for case,start,base,truth,events in variants(scene,name,seed,CASES):
        packets,_ = retime(events,'strict',base,truth,end)
        arms = {}
        for shift in (0,size,-size):
            plain = detect(scene,packets,start,shift,scene[5])
            moved = {}
            if shift:
                if (start,shift) not in frames:
                    frames[start,shift] = perturb(scene,start,shift)
                moved = detect(scene,packets,start,shift,frames[start,shift])
                for z in LEVELS:
                    key = f'{z}_motion'
                    if plain.get(key)!=moved.get(key):
                        raise ValueError('optical intervention affected motion fit')
            arms[str(shift)] = [plain,moved]
        yield dict(seed=seed,name=name,case=case,size=size,arms=arms)


def run(cache,start,count):
    fleet = Fleet()
    for seed in range(start,start+count):
        for name in names('test'):
            yield from trial(draw(name,seed,cache,fleet),name,seed)
        print(seed,flush=True)


def outcome(arms,size,key):
    false = key in arms['0'][0]
    counts = dict(false=int(false),raw=0,wrong=0,signed=0,within5=0,matched=0,selective5=0,
                  ahead=0,behind=0)
    errors,delays = [],[]
    for shift in (size,-size):
        original,moved = arms[str(shift)]
        counts['matched'] += int(key in moved)
        if key not in original:
            continue
        early,verified,value,delay = original[key]
        counts['raw'] += 1
        counts['wrong'] += int(not verified)
        if early or false or not verified or value*shift<=0.:
            continue
        counts['signed'] += 1
        errors.append(abs(value-shift))
        delays.append(delay)
        if errors[-1]<=5.:
            counts['within5'] += 1
            counts['selective5'] += int(key not in moved)
            counts['ahead' if shift>0 else 'behind'] += 1
    return counts,errors,delays


def report(data,start,count):
    expected = {(s,n,c) for s in range(start,start+count) for n in names('test') for c in CASES}
    groups = defaultdict(list)
    for r in data:
        expected.remove((r['seed'],r['name'],r['case']))
        amount = SIZES[r['seed']%3]
        if r['size']!=amount or set(r['arms'])!={'0',str(amount),str(-amount)}:
            raise ValueError('unpaired trial')
        groups[r['case'],amount].append(r)
    if expected:
        raise ValueError('incomplete run')
    for (case,size),rows in sorted(groups.items()):
        baseline = [outcome(r['arms'],size,'4.4_level')[0] for r in rows]
        for z in LEVELS:
            for gate in GATES:
                results = [outcome(r['arms'],size,f'{z}_{gate}') for r in rows]
                counts,errors,delays = zip(*results)
                total = dict(case=case,size=size,z=z,gate=gate,controls=len(rows),n=2*len(rows))
                total.update({k:sum(x[k] for x in counts) for k in counts[0]})
                for key in ('false','within5','matched','selective5'):
                    def values(entries):
                        return np.array([x[key] for x in entries])/(1 if key=='false' else 2)
                    total[key+'_pp'],total[key+'_se'] = paired(
                        values(counts),values(baseline),[r['seed'] for r in rows])
                for key,items in [('error_m',errors),('delay_s',delays)]:
                    vals = [v for arr in items for v in arr]
                    total[key] = round(median(vals),4) if vals else ''
                yield total


def by_clip(data):
    """Expose view-dependent failures hidden by pooled sensitivity."""
    groups = defaultdict(list)
    for r in data:
        if r['case']=='step' and r['size']==25:
            groups[r['name']].append(r)
    for name,records in sorted(groups.items()):
        for gate in ('motion','level','difference'):
            scores = [outcome(r['arms'],25,'4.4_'+gate)[0] for r in records]
            yield dict(clip=name,gate=gate,controls=len(scores),n=2*len(scores),
                       **{k:sum(s[k] for s in scores) for k in scores[0]})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--start',type=int,default=773001)
    p.add_argument('--count',type=int,default=36)
    a = p.parse_args()
    if a.count<9 or a.count%9:
        p.error('use a positive multiple of nine seeds')
    a.folder.mkdir(parents=True,exist_ok=False)
    path = a.folder/'arms.gz'
    with gzip.open(path,'xt',encoding='utf8') as f:
        for item in run(a.cache,a.start,a.count):
            f.write(json.dumps(item,allow_nan=False,separators=(',',':'))+'\n')
    with gzip.open(path,'rt',encoding='utf8') as f:
        save(a.folder/'summary.csv',report(map(json.loads,f),a.start,a.count))
    with gzip.open(path,'rt',encoding='utf8') as f:
        save(a.folder/'views.csv',by_clip(map(json.loads,f)))
