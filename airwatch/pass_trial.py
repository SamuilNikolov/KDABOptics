"""Compare generic crop votes on independently annotated full-length recordings."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

import cv2

from .coco_replay import Hybrid,CPU
from .footage import timestamps
from .footage_score import iou,LABELS
from .images import Sweep
from .optical_demo import combine
from .pass_checks import AIRPORTS,bounds
from .pass_vote import Probe
from .primary_score import verify
from .transfer_check import heads


# The three controls have no correct class in the five-way model.
OUTSIDE = {
    'delta':'0873a909bcffe5be8ac8967157b1746527a24e7095efece942593f3d5163b6d8',
    'cve':'e7b90218ba1ce74b2921e9b4e78eac8d7b5a83d5f061e920d8b01c1fde6db67b',
    'eko':'df8e16c6395b8616f8b199a6e4fbefb9a41cf03a6625acd8a74a8ab31d56d5c2',
}


def source(name):
    if name in OUTSIDE:
        return 'webm',1920,1080,None,'unsupported',OUTSIDE[name]
    return AIRPORTS[name]


def score(name,rows,refs,expected):
    """A family agreement is distinct from an exact subtype match."""
    if len(rows)!=len(refs) or {r['frame'] for r in rows}!=set(refs):
        raise ValueError('missing or repeated frame')
    for mode in rows[0]['labels']:
        counts = Counter()
        for r in rows:
            box = r['box']
            label = r['labels'][mode]
            if label and box is None:
                raise ValueError('type without proposal')
            if box is None or iou(box,refs[r['frame']])<.5:
                counts['miss'] += 1
                counts['other_box'] += box is not None
                counts['other_typed'] += bool(label)
            else:
                counts['located'] += 1
                counts['airplane'] += r['source']=='airplane'
                counts['unpaired'] += not r['pair']
                counts['agree' if label==expected else 'disagree' if label else 'unresolved'] += 1
        keys = ('located','miss','airplane','unpaired','agree','disagree','unresolved',
                'other_box','other_typed')
        scope = 'unsupported' if name in OUTSIDE else 'variant' if name=='b739' else 'family'
        yield dict(clip=name,scope=scope,
                   mode=mode,checks=len(refs),**{k:counts[k] for k in keys})


def streams(folder,name):
    ext,w,h,_,_,digest = source(name)
    file = folder/f'{name}.{ext}'
    if sha256(file.read_bytes()).hexdigest()!=digest:
        raise ValueError('wrong media')
    pts = timestamps(file)
    result = []
    for mode in ('auto' if name in OUTSIDE else 'guarded','supported'):
        stats = json.loads((folder/f'{name}-{mode}-stats.json').read_bytes())
        with (folder/f'{name}-{mode}.jsonl').open(encoding='utf8') as f:
            rows = list(map(json.loads,f))
        if (verify(rows,stats)!=(digest,[w,h],pts[::3].tolist()) or
                stats['frames']!=len(pts) or
                (mode!='supported' and stats['profile']!='Guarded 811') or
                (mode=='supported' and 'prior frame support' not in stats['profile'])):
            raise ValueError('mismatched replay')
        result.append(rows)
    return file,pts,*result


def infer(folder,name,model,pair,stop):
    file,pts,guard,support = streams(folder,name)
    detector = Hybrid(model)
    probe = Probe(pair)
    sweep = Sweep('slow_search')
    cap = cv2.VideoCapture(str(file))
    try:
        for i,t in enumerate(pts):
            if stop():
                raise InterruptedError('stop requested')
            if not cap.grab():
                raise ValueError('short video')
            if i%3:
                continue
            ok,image = cap.retrieve()
            if not ok or image.shape[:2][::-1]!=source(name)[1:3]:
                raise ValueError('invalid frame')
            sweep.update(image,t-pts[0])
            g = guard[i//3]['detections']
            result = combine(detector.detect(image),support[i//3]['detections'],g)
            labels = probe.step(t,sweep.short_planes(),result)
            box = result['box']
            overlap = box is not None and any(iou(r['box'],box)>=.5 for r in g)
            yield dict(frame=i,pts_s=t,box=box,source=result['source'],pair=overlap,labels=labels)
        if cap.grab():
            raise ValueError('trailing video')
    finally:
        cap.release()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('model',type=Path)
    parser.add_argument('--clip',choices=[*AIRPORTS,*OUTSIDE],nargs='+',default=list(AIRPORTS))
    args = parser.parse_args()
    deadline = time.monotonic()+1800
    cv2.setNumThreads(1)
    model = CPU(args.model,2)
    pair = heads()

    def stop():
        return (time.monotonic()>=deadline or (args.folder/'STOP').exists() or
                (args.folder/'coherence'/'STOP').exists())

    output = []
    for name in args.clip:
        full = list(infer(args.folder,name,model,pair,stop))
        refs = {i:r[2] for i,r in LABELS[name].items()} if name in OUTSIDE else bounds(name)
        rows = [r for r in full if r['frame'] in refs]
        output.extend(score(name,rows,refs,source(name)[4]))
    writer = csv.DictWriter(sys.stdout,fieldnames=list(output[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(output)
