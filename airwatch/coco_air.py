"""Optional offline generic airplane localization on fixed sparse video samples."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import time

from . import canberra
from .footage_score import LABELS,iou,negative,score


HASH = 'a79551df90c79834bcd3bb3845ef9d966b5449a3a9b2833ae8404778ca5d65d2'
CLIPS = dict(LABELS,cbr=canberra.LABELS,accra=None)
CUTS = (.1,.25,.5)


def load(path):
    if sha256(path.read_bytes()).hexdigest()!=HASH:
        raise ValueError('expected the verified public SSDLite checkpoint')
    import torch
    from torchvision.models.detection import (ssdlite320_mobilenet_v3_large,
                                               SSDLite320_MobileNet_V3_Large_Weights as Weights)
    model = ssdlite320_mobilenet_v3_large(weights=None,weights_backbone=None,score_thresh=.09)
    model.load_state_dict(torch.load(path,weights_only=True,map_location='cpu'))
    return model.eval(),Weights.COCO_V1.meta['categories'].index('airplane')


def origins(length,tile):
    if length<=tile:
        return [0]
    stride = 3*tile//4
    n = (length-tile+stride-1)//stride
    return [round(i*(length-tile)/n) for i in range(n+1)]


def windows(w,h,tile=640):
    yield 0,0,w,h
    if max(w,h)>tile:
        for y in origins(h,tile):
            for x in origins(w,tile):
                yield x,y,min(x+tile,w),min(y+tile,h)


def suppress(rows):
    accepted = []
    for item in sorted(rows,key=lambda r:-r['score']):
        if all(iou(item['box'],a['box'])<.45 for a in accepted):
            accepted.append(item)
        if len(accepted)==3:
            break
    return accepted


def detect(model,category,frame,mono,tile):
    import cv2
    import torch
    if mono:
        pixels = cv2.cvtColor(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),cv2.COLOR_GRAY2RGB)
    else:
        pixels = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
    h,w = pixels.shape[:2]
    boxes = list(windows(w,h)) if tile else [(0,0,w,h)]
    rows = []
    with torch.inference_mode():
        for k in range(0,len(boxes),4):
            chunk = boxes[k:k+4]
            images = [torch.from_numpy(pixels[y:b,x:r]).permute(2,0,1).float()/255
                      for x,y,r,b in chunk]
            for region,result in zip(chunk,model(images),strict=True):
                x,y = region[:2]
                for j in (result['labels']==category).nonzero().flatten().tolist():
                    l,t,r,b = result['boxes'][j].tolist()
                    if l<r and t<b:
                        rows.append(dict(model=None,box=[l+x,t+y,r+x,b+y],
                                         score=float(result['scores'][j])))
    return suppress(rows)


def replay(folder,clip,model,category,stop):
    import cv2
    labels = CLIPS[clip]
    frames = sorted(labels) if labels else list(range(30,1100,90))
    path = folder/f'{clip}.webm'
    original = json.loads((folder/f'{clip}-primary-stats.json').read_bytes())
    if sha256(path.read_bytes()).hexdigest()!=original['sha256']:
        raise ValueError('unexpected media digest')
    video = cv2.VideoCapture(str(path))
    groups = {(gray,tile):[] for gray in (False,True) for tile in (False,True)}
    durations = dict.fromkeys(groups,0.)
    try:
        for i in range(frames[-1]+1):
            if not video.grab():
                raise ValueError('incomplete recording')
            if i not in frames:
                continue
            ok,frame = video.retrieve()
            if not ok or list(frame.shape[:2][::-1])!=original['dimensions']:
                raise ValueError('bad frame')
            for gray,tile in groups:
                if stop():
                    raise InterruptedError('requested stop')
                start = time.perf_counter()
                items = detect(model,category,frame,gray,tile)
                durations[gray,tile] += time.perf_counter()-start
                groups[gray,tile].append(dict(frame=i,detections=items))
    finally:
        video.release()
    for (gray,tile),all_rows in groups.items():
        for cutoff in CUTS:
            for limit in (1,3):
                selected = [dict(r,detections=[a for a in r['detections'][:limit]
                                               if a['score']>=cutoff]) for r in all_rows]
                counts = score(selected,labels) if labels else negative(selected)
                for group,stats in counts.items():
                    yield dict(clip=clip,group=group,mono=int(gray),tiles=int(tile),
                               cutoff=cutoff,limit=limit,frames=stats['frames'],
                               localized=stats['localized'],missed=stats['miss'],
                               unmatched=stats['unmatched'],ms_per_frame=round(
                                   1000*durations[gray,tile]/len(frames),3))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    def stop():
        return (time.time()>=a.until.timestamp() or (a.folder/'STOP').exists() or
                (a.folder/'coherence'/'STOP').exists())
    import cv2
    import torch
    import numpy as np
    cv2.setNumThreads(1)
    torch.set_num_threads(1)
    net,category = load(a.folder/'ssdlite.pth')
    detect(net,category,np.zeros((320,320,3),dtype=np.uint8),False,False)
    rows = []
    for clip in CLIPS:
        rows.extend(replay(a.folder,clip,net,category,stop))
        print('Completed',clip,flush=True)
    with a.output.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
