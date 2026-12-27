"""Sparse development comparison on licensed, local recordings and weather photos."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np

from .airframe_review import Review,decision
from .coco_air import CLIPS
from .coco_replay import CPU,Hybrid
from .footage import timestamps
from .footage_score import iou
from .pass_checks import AIRPORTS,bounds
from .primary_score import verify


# Approximate limits marked in scaled, 640-pixel-wide reference pictures.
WET = {
 'wet0':('A320 family',(130,135,538,256),'27f721396915fc187894f9c7f9ef50dc75de63a4fa8b963ea276c384cc5240c2'),
 'wet1':('737',(26,51,609,240),'90edeab0489ecc5ef32a2cae525b75be21ccd6d939bf81f643e02915f5f9358b'),
 'wet7':('737',(145,161,526,291),'fcce772fd78432bdcf6fae61e0f538404bd20fa193b96d208d7a13827ddf5f50'),
}
TARGET = dict(bbu='A320 family',b739='737',bhx='737',bre='737',pdx='A320 family',
              delta='A330',levec='Cessna 172',cbr='737',eko='C182',cve='C182',accra='absent')
ORIGINAL = {
    'pdx':'99ec6caa0e4cd7adaa9ba54832af4b1ca06bf2c935ffa06abffd295f02512740',
    'delta':'0873a909bcffe5be8ac8967157b1746527a24e7095efece942593f3d5163b6d8',
    'levec':'946b37fb764df381bd8a486746b08c4e0303ae04a7c5e3de0ae93b876a3faee9',
    'cbr':'b3dfb376dffe26d5f930042d0804bf4aef525022f146b81e657603c38f1aaf5c',
    'eko':'df8e16c6395b8616f8b199a6e4fbefb9a41cf03a6625acd8a74a8ab31d56d5c2',
    'cve':'e7b90218ba1ce74b2921e9b4e78eac8d7b5a83d5f061e920d8b01c1fde6db67b',
    'accra':'cc08254a9c8e87c867e269723022bc0daba466ed96bb4bc236430819bd607f78',
}


def sources(folder,name):
    if name in WET:
        _,box,digest = WET[name]
        raw = (folder/'Wet'/(name+'.jpg')).read_bytes()
        if sha256(raw).hexdigest()!=digest:
            raise ValueError('wrong photo')
        img = cv2.imdecode(np.frombuffer(raw,dtype='u1'),cv2.IMREAD_COLOR)
        yield 0,img,[],[x*img.shape[1]/640 for x in box]
        return
    path = folder/(name+'.'+(AIRPORTS[name][0] if name in AIRPORTS else 'webm'))
    stats = json.loads((folder/f'{name}-supported-stats.json').read_bytes())
    with (folder/f'{name}-supported.jsonl').open(encoding='utf8') as f:
        fallback = list(map(json.loads,f))
    key = verify(fallback,stats)
    if (sha256(path.read_bytes()).hexdigest()!=key[0] or timestamps(path)[::3].tolist()!=key[2]
            or 'prior frame support' not in stats['profile']):
        raise ValueError('different media or timing')
    if key[0]!=(AIRPORTS[name][5] if name in AIRPORTS else ORIGINAL[name]):
        raise ValueError('wrong aircraft recording')
    if name in AIRPORTS:
        labels = bounds(name)
    elif name=='accra':
        labels = dict.fromkeys(range(30,1100,90))
    else:
        labels = {i:row[2] for i,row in CLIPS[name].items()}
    cap = cv2.VideoCapture(str(path))
    try:
        for i in range(max(labels)+1):
            if not cap.grab():
                raise ValueError('short recording')
            if i not in labels:
                continue
            ok,img = cap.retrieve()
            if not ok or list(img.shape[:2][::-1])!=key[1]:
                raise ValueError('frame mismatch')
            yield i,img,fallback[i//3]['detections'],labels[i]
    finally:
        cap.release()


def proposals(folder,network,clips):
    for name in clips:
        expected = WET[name][0] if name in WET else TARGET[name]
        for idx,frame,fallback,ref in sources(folder,name):
            if (folder/'STOP').exists() or (folder/'coherence'/'STOP').exists():
                raise InterruptedError('requested stop')
            detections = network.detect(frame) or fallback
            box = detections[0]['box'] if detections else None
            located = ref is not None and box is not None and iou(box,ref)>=.5
            yield dict(clip=name,frame=idx,expected=expected,located=int(located),
                       box=int(box is not None)),frame,box


def evaluate(folder,network,model,clips):
    for info,frame,box in proposals(folder,network,clips):
        for side,mode in ((224,'rgb'),(224,'mono'),(224,'contrast'),(140,'mono')):
            row = dict(**info,mode=mode,side=side,top='',variant='',released='',prob='',ms='')
            if box is not None:
                scores,variant,ms = model.run(frame,box,mode,side)
                row.update(top=max(scores,key=scores.get),variant=variant,released=decision(scores) or '',
                           prob=round(max(scores.values()),5),ms=round(ms,3))
            yield row


def summary(rows):
    for key in dict.fromkeys((r['clip'],r['mode'],r['side']) for r in rows):
        tests = [r for r in rows if (r['clip'],r['mode'],r['side'])==key]
        matches = [r for r in tests if int(r['located'])]
        correct = sum(r['released']==r['expected'] for r in matches)
        silent = sum(not r['released'] for r in matches)
        timings = [float(r['ms']) for r in tests if r['ms']!='']
        yield dict(clip=key[0],mode=key[1],side=key[2],checks=len(tests),located=len(matches),
                   forced_match=sum(r['top']==r['expected'] for r in matches),
                   agree=correct,wrong=len(matches)-silent-correct,withheld=silent,
                   other_box=sum(int(r['box'])-int(r['located']) for r in tests),
                   other_typed=sum(not int(r['located']) and bool(r['released']) for r in tests),
                   median_ms=round(float(np.median(timings)),2) if timings else '')


def write(file,rows):
    with file.open('x',encoding='utf8',newline='') as f:
        writer = None
        for row in rows:
            if writer is None:
                writer = csv.DictWriter(f,list(row),lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
            f.flush()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--clips',nargs='+',default=[*WET,*TARGET],choices=[*WET,*TARGET])
    args = p.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    cv2.setNumThreads(1)
    network = Hybrid(CPU(args.folder/'cpu88.onnx',2))
    model = Review(args.folder/'Wet'/'fgvc')
    data = args.out/'checks.csv'
    write(data,evaluate(args.folder,network,model,args.clips))
    with data.open(encoding='utf8') as f:
        write(args.out/'summary.csv',summary(list(csv.DictReader(f))))
