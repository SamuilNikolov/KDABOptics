"""Check two independent silhouette histories on one detector under matched paint edits."""
import argparse
from datetime import datetime,timezone
from itertools import product
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .decision_pairs import decide,POLICIES
from .geometry import describe
from .infer import Network,DetailDetector,Tracker
from .masks import masks
from .paint_replay import VARIANTS,repaint
from .paint_stability import compare,load_paint,PROBES,aggregate
from .recordings import Recording,STORE,evaluation_labels,read
from .reserve_audit import timing
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import commit
from .score import table
from .shape import Shape,BUNDLE
from .weather_campaign import lock
from .weather_data import ROOT,MODES

METHODS = (*POLICIES,'stock')
ACTORS = ('DA42','DA62')


class Pair:
    """One stationary video stream, one shared tracker, two separate outline histories."""
    def __init__(self,lens,net,segment,outline):
        self.lens = lens
        self.search = DetailDetector(net,mode='timed')
        self.tracker = Tracker()
        self.heads = Shape(segment,outline),Shape()
        self.last = -np.inf

    def step(self,image,t):
        if not np.isfinite(t) or t<=self.last or image.shape!=(self.lens.h,self.lens.w):
            raise ValueError('expected a calibrated monochrome frame and increasing time')
        self.last = t
        tracks = self.tracker.step(t,self.search.detect(image,t))
        result = []
        for tr in tracks:
            a,b = [describe(tr,self.lens,shape_only=True,shape_result=head.step(self.search.planes,t,tr))
                   for head in self.heads]
            if a is None and b is None:
                continue
            if a is None or b is None or a['track']!=b['track'] or a['center_px']!=b['center_px']:
                raise ValueError('inconsistent track geometry')
            x,y = a['visual_model'],b['visual_model']
            result.append((a['center_px'],dict(**decide(x,y),stock=y)))
        return result


def counts(actor,policy,original,edited):
    if not original or len(original)!=len(edited):
        raise ValueError('unpaired paint samples')
    row = dict(n=len(original),found=0,decided=0,correct=0,detection_changes=0,
               decision_changes=0,paired=0,switches=0)
    for a,b in zip(original,edited,strict=True):
        x,y = (r[policy] if r is not None else None for r in (a,b))
        row['found'] += b is not None
        row['decided'] += bool(y)
        row['correct'] += y==actor
        row['detection_changes'] += (a is None)!=(b is None)
        row['decision_changes'] += bool(x)!=bool(y)
        if x and y:
            row['paired'] += 1
            row['switches'] += x!=y
    return row


def inputs(seed):
    files = [ROOT/f'Robust{seed}/detail.onnx',ROOT/f'Edge{seed}/mask.onnx',
             ROOT/f'Balanced{seed}/outline.onnx',BUNDLE/'mask.onnx',BUNDLE/'outline.onnx']
    paths = {}
    for phase in MODES:
        folder = STORE/f'WX_Heavy_{phase}'
        if read(folder/'request.json')['offline'] is not True or read(folder/'state.json')['stage']!='complete':
            raise ValueError('expected complete local development recordings')
        for video in sorted(folder.glob('*/Live.mp4')):
            actor = read(video.parent/'trial.json')['actor']
            if actor in ACTORS:
                if (actor,phase) in paths:
                    raise ValueError('duplicate recording')
                paths[actor,phase] = video.parent
    if set(paths)!=set(product(ACTORS,MODES)):
        raise ValueError('missing recording')
    return files,paths


def plan(seed,files,paths):
    files = list(files)
    files.extend(Path(__file__).with_name(k+'.py') for k in (
        'paired_paint','decision_pairs','paint_replay','masks','shape','infer','geometry','images'))
    for path in paths.values():
        files.extend(path/k for k in ('trial.json','Live.mp4','timestamps.csv','film.json'))
    for family in ('Detect','Balanced'):
        files.append(ROOT/f'PaintCheck{family}{seed}/full_paint.csv')
    return dict(seed=seed,stride=3,variants=list(VARIANTS),methods=list(METHODS),
                sources={p.relative_to(BUNDLE.parent).as_posix():digest(p) for p in files})


def capture(path,actor,net,segment,outline):
    rec = Recording(path)
    gt = evaluation_labels(rec)
    if gt['model']!=actor or set(rec.lenses)!={0}:
        raise ValueError('unexpected recording')
    engines = {k:Pair(rec.lenses[0],net,segment,outline) for k in VARIANTS}
    data = {k:[] for k in VARIANTS}
    times = []
    last = -np.inf
    for i,image in rec.frames(3,decoder_threads=1):
        t = rec.scene[i]
        if t<=last:
            continue
        last = t
        center,width = gt['center'][i],gt['size'][i,0]
        shade = masks(actor,rec.lenses[0],gt['state'][i],center,width)
        gray = cv2.cvtColor(rec.crop(image),cv2.COLOR_BGR2GRAY)
        for key,engine in engines.items():
            frame = repaint(gray,shade,center,width,key)
            start = perf_counter()
            obs = engine.step(frame,t)
            times.append((perf_counter()-start)*1000)
            if gt['visible'][i]:
                distances = [np.linalg.norm(point-center)/width for point,_ in obs]
                row = obs[int(np.argmin(distances))][1] if distances and min(distances)<.25 else None
                data[key].append(row)
    return dict(data=data,timing=timing(times))


def evaluate(samples,controls):
    detail = []
    for (actor,phase),sample in samples.items():
        data = sample['data']
        for policy in METHODS:
            original = data['original']
            base = counts(actor,policy,original,original)
            for variant in VARIANTS[1:]:
                edited = counts(actor,policy,original,data[variant])
                score = compare(base,edited)
                if policy in controls and score!=controls[policy][actor,phase,variant]:
                    raise ValueError(f'control mismatch {actor} {phase} {variant} {policy}')
                detail.append(dict(actor=actor,phase=phase,variant=variant,policy=policy,**score))
    return detail


def run(dest,seed):
    files,paths = inputs(seed)
    controls = {k:load_paint(ROOT,f,seed) for k,f in [('base','Balanced'),('stock','Detect')]}
    spec = plan(seed,files,paths)
    dest.mkdir(exist_ok=True)
    if (dest/'receipt.json').exists():
        raise ValueError('completed comparison')
    cv2.setNumThreads(1)
    net = Network(files[0],backend='cpu')
    samples,records = {},{}
    for (a,p),path in paths.items():
        file = dest/f'{a}_{p}.json'
        key = dict(plan=identifier(spec),actor=a,phase=p)
        if not file.exists():
            commit(file,dict(identity=key,**capture(path,a,net,*files[1:3])))
        item = read(file)
        if identifier(item['data'])!=item['sha256'] or item['data']['identity']!=key:
            raise ValueError('changed paint capture')
        samples[a,p] = item['data']
        records[file.name] = item['sha256']
        print(datetime.now(timezone.utc).isoformat(),seed,a,p,item['data']['timing'],flush=True)
    rows = evaluate(samples,controls)
    if spec!=plan(seed,files,paths):
        raise ValueError('inputs changed during replay')
    totals = []
    for method,area in product(METHODS,PROBES):
        group = [{k:v for k,v in r.items() if k not in ('actor','phase','variant','policy')}
                 for r in rows if r['policy']==method and r['variant'] in PROBES[area]]
        totals.append(dict(policy=method,area=area,**aggregate(group)))
    table(dest/'samples.csv',rows)
    table(dest/'totals.csv',totals)
    table(dest/'timing.csv',[dict(actor=a,phase=p,**s['timing']) for (a,p),s in samples.items()])
    write_once(dest/'receipt.json',dict(spec=spec,records=records,
               tables={p.name:digest(p) for p in dest.glob('*.csv')}))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('seed',type=int)
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local experiment name')
    with lock('paired_paint.lock'):
        run(ROOT/args.name,args.seed)
