"""Whole-frame parity and limited fallback study. Local checkpoints only."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np

from . import coco_air as air
from . import coco_cpu as cpu
from .primary_score import verify


def difference(original,accelerated):
    if len(original)!=len(accelerated):
        raise ValueError('proposal count changed')
    score = edge = 0.
    for a,b in zip(original,accelerated,strict=True):
        score = max(score,abs(a['score']-b['score']))
        edge = max(edge,max(abs(x-y) for x,y in zip(a['box'],b['box'],strict=True)))
    flips = sum([r['score']>=cut for r in original]!=[r['score']>=cut for r in accelerated]
                for cut in air.CUTS)
    return score,edge,flips


def choose(rows,cut,fallback):
    if rows and rows[0]['score']>=cut:
        return rows[:1]
    return fallback[:1]


def frames(folder,name):
    import cv2
    clip = folder/f'{name}.webm'
    loaded = {}
    key = None
    for mode in ('primary','supported','pan'):
        stats = json.loads((folder/f'{name}-{mode}-stats.json').read_bytes())
        with (folder/f'{name}-{mode}.jsonl').open(encoding='utf8') as f:
            records = list(map(json.loads,f))
        current = verify(records,stats)
        if key is not None and key!=current:
            raise ValueError('unpaired fallback replay')
        key = current
        loaded[mode] = {r['frame']:r['detections'] for r in records}
    if sha256(clip.read_bytes()).hexdigest()!=key[0]:
        raise ValueError('media digest changed')
    labels = air.CLIPS[name]
    samples = sorted(labels) if labels else list(range(30,1100,90))
    video = cv2.VideoCapture(str(clip))
    try:
        for i in range(samples[-1]+1):
            if not video.grab():
                raise ValueError('incomplete clip')
            if i in samples:
                ok,frame = video.retrieve()
                if not ok or list(frame.shape[:2][::-1])!=key[1]:
                    raise ValueError('invalid frame')
                yield i,frame,{k:rows[i] for k,rows in loaded.items()}
    finally:
        video.release()


def compare(folder,output,until):
    import cv2
    import torch
    torch.set_num_threads(1)
    cv2.setNumThreads(1)
    def stop():
        if (time.time()>=until or (folder/'STOP').exists() or
                (folder/'coherence'/'STOP').exists()):
            raise InterruptedError('requested stop')
    stop()
    net,label = cpu.export(folder/'ssdlite.pth',output)
    fast = cpu.CPU(output)
    blank = np.zeros((320,320,3),np.uint8)
    for _ in range(3):
        fast.detect(blank)
        air.detect(net,label,blank,False,False)
    comparison = []
    timing = []
    for name,labels in air.CLIPS.items():
        results = {}
        for i,frame,motion in frames(folder,name):
            for mono in (False,True):
                stop()
                def slow():
                    return air.detect(net,label,frame,mono,False)
                def quick():
                    return fast.detect(frame,mono)
                calls = [slow,quick]
                pairs = {}
                for call in (calls if (i//3+int(mono))%2 else reversed(calls)):
                    t = time.perf_counter()
                    values = call()
                    pairs[call] = (values,1000*(time.perf_counter()-t))
                old,t1 = pairs[slow]
                new,t2 = pairs[quick]
                errors = difference(old,new)
                timing.append((mono,t1,t2,*errors))
                for cut in air.CUTS:
                    for rule in ('none','supported','pan'):
                        rows = choose(new,cut,motion.get(rule,[]))
                        results.setdefault((mono,cut,rule),[]).append(dict(frame=i,detections=rows))
        for (mono,cut,rule),rows in results.items():
            counts = air.score(rows,labels) if labels else air.negative(rows)
            for group,r in counts.items():
                comparison.append(dict(clip=name,group=group,mono=int(mono),cut=cut,fallback=rule,
                    samples=r['frames'],localized=r['localized'],missed=r['miss'],unmatched=r['unmatched']))
        print('Compared',name,flush=True)
    metrics = []
    for mono in (0,1):
        _,t1,t2,score,box,flips = np.array([r for r in timing if r[0]==mono]).T
        row = dict(mono=mono,n=len(t1),score_error=float(score.max()),pixel_error=float(box.max()),
                   threshold_changes=int(flips.sum()))
        for name,t in (('torch',t1),('ort',t2)):
            row.update({name+'_avg_ms':round(float(t.mean()),3),
                        name+'_p50_ms':round(float(np.median(t)),3),
                        name+'_p95_ms':round(float(np.quantile(t,.95)),3)})
        metrics.append(row)
    return comparison,metrics


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800:
        p.error('timezone-aware deadline within three hours required')
    paths = [a.output.with_suffix(ext) for ext in ('.onnx','.csv','.timing.csv')]
    if any(x.exists() for x in paths):
        p.error('fresh path prefix required')
    data = compare(a.folder,paths[0],a.until.timestamp())
    for path,records in zip(paths[1:],data,strict=True):
        with path.open('x',encoding='utf8',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
