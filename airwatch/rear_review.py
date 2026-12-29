"""Offline review sheets for rear-view geometry, with no detector overlays."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import time

import cv2
import numpy as np

from .field_scale import digest
from .fixed_controls import sufficient
from .pass_checks import AIRPORTS

SCHEDULE={'bhx':(546,12),'bbu':(960,24)}
SEED=('bhx',702)
WIDTH=480
TOTAL=24


def schedule(source):
    first,step=SCHEDULE[source]
    return list(range(first,first+TOTAL*step,step))


def images(path,name,stop):
    _,w,h,_,_,sha=AIRPORTS[name]
    if digest(path)!=sha:
        raise ValueError('wrong input')
    size=(WIDTH,round(h*WIDTH/w))
    cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    slots=schedule(name)
    try:
        for i in range(slots[-1]+1):
            if i%30==0:
                stop()
            if not cap.grab():
                raise ValueError('short recording')
            if i not in slots:
                continue
            ok,img=cap.retrieve()
            if not ok or img.shape!=(h,w,3):
                raise ValueError('dimensions changed')
            yield i,cv2.resize(img,size,interpolation=cv2.INTER_AREA)
    finally:
        cap.release()


def reference(source):
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
        if meta['study']!='pair_context_v1' or any(
              meta['hashes'][k+'_clip']!=AIRPORTS[k][-1] for k in SCHEDULE):
            raise ValueError('different reference recordings')
        result={(k,i):t for k,i,t in db.execute('SELECT source,frame,t_s FROM observations')
                if k in SCHEDULE and i in schedule(k)}
    if len(result)!=2*TOTAL:
        raise ValueError('missing frame reference')
    return result


def panel(img,index,t):
    h,w=img.shape[:2]
    out=cv2.copyMakeBorder(img,22,22,30,30,cv2.BORDER_CONSTANT,value=(15,15,15))
    def text(label,x,y):
        cv2.putText(out,str(label),(x,y),cv2.FONT_HERSHEY_SIMPLEX,.34,(252,251,220),1,cv2.LINE_AA)
    for y in range(0,h,20):
        text(y,4,y+26)
        text(y,w+32,y+26)
    for x in range(0,w,40):
        text(x,x+22,15)
        text(x,x+22,h+37)
        for y in range(0,h,20):
            out[22+y,30+x]=(40,245,250)
    text(index,w+5,15)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('context','bhx','bbu','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.until.tzinfo is None or a.output.exists():
        p.error('fresh destination and deadline with offset required')
    def stop():
        while True:
            if datetime.now(timezone.utc)>=a.until or any(
                    (d/'STOP').exists() for d in [a.output.parent,a.output,*a.stop_dir]):
                raise InterruptedError('stop or time limit')
            if sufficient(384):
                break
            time.sleep(5.)
    stop()
    cv2.setNumThreads(1)
    times=reference(a.context)
    a.output.mkdir()
    for k in SCHEDULE:
        block=[]
        for j,(i,img) in enumerate(images(getattr(a,k),k,stop)):
            block.append(panel(img,i,times[k,i]))
            if len(block)==8:
                path=a.output/f'{k}{j//8+1}.png'
                if not cv2.imwrite(str(path),np.vstack([np.hstack(block[l:l+2]) for l in range(0,8,2)])):
                    raise ValueError('writing review failed')
                block=[]


if __name__=='__main__':
    main()
