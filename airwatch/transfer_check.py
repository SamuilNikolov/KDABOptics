"""Diagnose the real-video type handoff. Sparse diagnostic only, no track claims."""
import argparse
from collections import Counter
import csv
import json
from hashlib import sha256
from pathlib import Path
import sys
import time

import cv2
import numpy as np

from .coco_air import CLIPS,iou
from .coco_replay import Hybrid,CPU
from .footage import timestamps
from .images import Sweep
from .optical_demo import combine
from .primary_score import verify
from .recordings import MODELS
from .refine import patch
from .reserve_protocol import ROOT,NETWORKS
from .shape import Shape,blend


def heads():
    _,mask,outline,second,other = [ROOT/n for n in NETWORKS]
    return Shape(mask,outline,'polarity'),Shape(second,other)


def evaluate_crop(pair,planes,box):
    left,top,right,bottom = box
    args = (left+right)/2,(top+bottom)/2,right-left
    g,d = [patch(image,*args) for image in planes]
    a,b = [head.predict(g,d)[1] for head in pair]
    p = blend(a,b,.5)
    if p is None:
        return None
    return MODELS[int(np.argmax(p))]


def status(result,guarded,target):
    """One mutually exclusive outcome for the published pairing rule."""
    if result['box'] is None or iou(result['box'],target)<.5:
        return 'miss'
    if not any(iou(r['box'],result['box'])>=.5 for r in guarded):
        return 'no_pair'
    return 'typed' if result['prediction'] else 'abstain'


def records(folder,clip,model,pair,stop):
    video = folder/f'{clip}.webm'
    key = None
    streams = []
    for mode in ('supported','auto'):
        stats = json.loads((folder/f'{clip}-{mode}-stats.json').read_bytes())
        with (folder/f'{clip}-{mode}.jsonl').open(encoding='utf8') as f:
            rows = list(map(json.loads,f))
        current = verify(rows,stats)
        if (key is not None and key!=current or
                mode=='auto' and stats['profile']!='Guarded 811' or
                mode=='supported' and 'prior frame support' not in stats['profile']):
            raise ValueError('unpaired or incorrect profile')
        streams.append(rows)
        key = current
    if sha256(video.read_bytes()).hexdigest()!=key[0] or timestamps(video)[::3].tolist()!=key[2]:
        raise ValueError('unexpected media or presentation times')
    support,guard = streams
    capture = cv2.VideoCapture(str(video))
    engine = Hybrid(model)
    sweep = Sweep('slow_search')
    labels = CLIPS[clip]
    try:
        for i in range(max(labels)+1):
            if stop():
                raise InterruptedError('stop requested')
            if not capture.grab():
                raise ValueError('missing source frame')
            if i%3:
                continue
            ok,image = capture.retrieve()
            if not ok or list(image.shape[:2][::-1])!=key[1]:
                raise ValueError('unexpected frame')
            j = i//3
            sweep.update(image,key[2][j]-key[2][0])
            if i not in labels:
                continue
            guarded = guard[j]['detections']
            result = combine(engine.detect(image),support[j]['detections'],guarded)
            # The manual reference is read only after both proposal paths.
            _,_,target = labels[i]
            outcome = status(result,guarded,target)
            planes = sweep.short_planes()
            if planes is None:
                raise ValueError('insufficient temporal context')
            width = target[2]-target[0]
            yield dict(outcome=outcome,width=width,
                       direct=evaluate_crop(pair,planes,result['box']) if outcome!='miss' else None,
                       manual=evaluate_crop(pair,planes,target))
    finally:
        capture.release()


def count(clip,observations):
    table = Counter()
    for row in observations:
        state = row['outcome']
        table[state] += 1
        table['targets'] += 1
        if state!='miss':
            table['located'] += 1
            table['below60'] += row['width']<60
            table['above324'] += row['width']>324
        for mode in ('manual','direct'):
            if mode=='direct' and state=='miss':
                continue
            table[mode+'_'+(row[mode] or 'empty')] += 1
    keys = ['targets','miss','located','no_pair','abstain','typed','below60','above324']
    keys += [mode+'_'+label for mode in ('direct','manual') for label in (*MODELS,'empty')]
    return dict(clip=clip,**{k:table[k] for k in keys})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('model',type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    model = CPU(args.model,2)
    pair = heads()
    deadline = time.monotonic()+1200

    def stop():
        return (time.monotonic()>=deadline or (args.folder/'STOP').exists() or
                (args.folder/'coherence'/'STOP').exists())

    data = [count(c,records(args.folder,c,model,pair,stop)) for c in CLIPS if CLIPS[c]]
    writer = csv.DictWriter(sys.stdout,fieldnames=list(data[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(data)
