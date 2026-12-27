"""Causal type corroboration from recent grayscale gradients on a cached box stream."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .airport_transfer import Gradients,fit,group,infer
from .coco_replay import CPU,Hybrid
from .footage import timestamps
from .footage_score import iou
from .optical_demo import combine,paired
from .primary_score import verify
from .review_eval import AIRPORTS,CLIPS,ORIGINAL,TARGET,bounds,summary,write


class Corroborate:
    def __init__(self):
        self.recent = deque(maxlen=5)
        self.box = self.last = None

    def step(self,t,box,label,gap):
        if not np.isfinite(t) or self.last is not None and t<=self.last:
            raise ValueError('invalid time')
        if box is None or self.box is None or t-self.last>.35 or iou(self.box,box)<.35:
            self.recent.clear()
        self.box,self.last = box,t
        while self.recent and t-self.recent[0][0]>.65:
            self.recent.popleft()
        if box is None:
            return ('','','')
        if not np.isfinite(gap) or gap<0 or label not in ('737','A320 family','other'):
            raise ValueError('invalid result')
        self.recent.append((t,label,gap))
        current = label if label!='other' and gap>.1 else ''
        consistent = sum(key==label for _,key,_ in self.recent)
        strong = sum(key==label and margin>.1 for _,key,margin in self.recent)
        return (current,current if consistent>=3 and strong>=2 else '',
                current if consistent==5 and strong>=4 else '')


def cache_boxes(folder,network,clip):
    """Recreate the box-only inputs without using any aircraft labels."""
    modern = clip in AIRPORTS
    ext = AIRPORTS[clip][0] if modern else 'webm'
    digest = AIRPORTS[clip][5] if modern else ORIGINAL[clip]
    path = folder/f'{clip}.{ext}'
    if sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('wrong recording')
    pts = timestamps(path)[::3].tolist()
    support = list(map(json.loads,(folder/f'{clip}-supported.jsonl').read_text(encoding='utf8').splitlines()))
    stats = json.loads((folder/f'{clip}-supported-stats.json').read_bytes())
    key = verify(support,stats)
    if key[0]!=digest or key[2]!=pts or 'prior frame support' not in stats['profile']:
        raise ValueError('incompatible replay')
    dest = folder/(clip+('-vote.jsonl' if modern else '-netdemo.jsonl'))
    rows = []
    cap = cv2.VideoCapture(str(path))
    try:
        for i,t in enumerate(pts):
            if (folder/'STOP').exists() or (folder/'coherence'/'STOP').exists():
                raise InterruptedError('requested stop')
            if not all(cap.grab() for _ in range(3 if i else 1)):
                raise ValueError('short recording')
            ok,img = cap.retrieve()
            if not ok:
                raise ValueError('decode error')
            boxes = network.detect(img)
            source = (combine(boxes,support[i]['detections'],None) if modern
                      else dict(detections=boxes))
            rows.append(dict(frame=3*i,pts_s=t,**source))
    finally:
        cap.release()
    with dest.open('x',encoding='utf8') as f:
        for row in rows:
            print(json.dumps(row,allow_nan=False),file=f)


def load_rows(folder,clip):
    def read(key):
        return list(map(json.loads,(folder/f'{clip}-{key}.jsonl').read_text(encoding='utf8').splitlines()))
    if clip in AIRPORTS:
        rows = read('vote')
        ext,_,_,_,_,digest = AIRPORTS[clip]
        refs = bounds(clip)
    else:
        rows = list(paired(read('netdemo'),read('supported')))
        ext,digest = 'webm',ORIGINAL[clip]
        refs = (dict.fromkeys(range(30,1100,90)) if clip=='accra' else
                {i:row[2] for i,row in CLIPS[clip].items()})
    path = folder/f'{clip}.{ext}'
    if sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('original footage required')
    pts = timestamps(path)[::3]
    if len(pts)!=len(rows) or any(row['frame']!=3*i or row['pts_s']!=pts[i] for i,row in enumerate(rows)):
        raise ValueError('invalid timing')
    return path,refs,rows


def replay(folder,clip,trained,controls):
    path,refs,rows = load_rows(folder,clip)
    if set(controls)!=set(refs):
        raise ValueError('incomplete checks')
    confirm = Corroborate()
    gradients = Gradients()
    cap = cv2.VideoCapture(str(path))
    timings = []
    try:
        for i,row in enumerate(rows):
            if (folder/'STOP').exists() or (folder/'coherence'/'STOP').exists():
                raise InterruptedError('requested stop')
            if not all(cap.grab() for _ in range(3 if i else 1)):
                raise ValueError('early EOF')
            box = row['box']
            no = row['frame']
            label,gap = '',0.
            if box is not None:
                ok,image = cap.retrieve()
                if not ok:
                    raise ValueError('decode error')
                start = perf_counter()
                # A motion estimate may project past the sensor border.
                # Clip the crop only, retaining the full proposal for IoU.
                h,w = image.shape[:2]
                visible = np.clip(box,0,[w,h,w,h])
                label,gap = infer(trained,gradients(image,visible))
            guesses = confirm.step(row['pts_s'],box,label,gap)
            if box is not None:
                timings.append((perf_counter()-start)*1e3)
            if no not in refs:
                continue
            ref = refs[no]
            located = int(box is not None and ref is not None and iou(box,ref)>=.5)
            check = controls[no]
            if (located,int(box is not None))!=(check['located'],check['box']):
                raise ValueError(f'different detection at {clip} {no}')
            for method,guess in zip(('single','recent','strict'),guesses,strict=True):
                yield dict(clip=clip,frame=no,mode=method,side=224,expected=TARGET[clip],
                           located=located,box=int(box is not None),top=label,released=guess,ms='')
    finally:
        cap.release()
    print(clip,len(rows),len(timings),round(float(np.median(timings)),3),flush=True)


def evaluate(folder,cache):
    rows = list(map(json.loads,(cache/'samples.jsonl').read_text().splitlines()))
    features = {}
    for i,r in enumerate(rows):
        if r['located'] and r['clip'] in TARGET:
            with np.load(cache/(r['clip']+str(r['frame'])+'.npz'),allow_pickle=False) as data:
                features[i] = data['hog']
    for clip in TARGET:
        controls = {r['frame']:r for r in rows if r['clip']==clip}
        yield from replay(folder,clip,fit(rows,features,group(clip)),controls)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('folder','cache','out'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--prepare',action='store_true',help='Generate missing detection streams')
    args = parser.parse_args()
    cv2.setNumThreads(1)
    if args.prepare:
        network = Hybrid(CPU(args.folder/'cpu88.onnx',2))
        for name in TARGET:
            if not (args.folder/(name+('-vote.jsonl' if name in AIRPORTS else '-netdemo.jsonl'))).exists():
                cache_boxes(args.folder,network,name)
    args.out.mkdir(parents=True,exist_ok=False)
    checks = list(evaluate(args.folder,args.cache))
    write(args.out/'checks.csv',checks)
    write(args.out/'summary.csv',({k:v for k,v in r.items() if k!='median_ms'} for r in summary(checks)))
