"""Pace encoded camera pairs at 30 Hz and choose work against the current monotonic clock."""
import argparse
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
import json
from math import isfinite
import mmap
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter,sleep

import cv2
import numpy as np

from .moving_replay import Eye,GroupTracker,movement
from .paired_models import fingerprint,image_signature
from .reserve_protocol import digest,identifier,write_once

# These four original recordings triggered replacement in the historical service replay.
VIEWS=(('crossing','three-decks'),('climb','backlight'),
       ('departure','high-noon'),('raised','backlight'))
MODES=('fifo','latest','stride20')
RATE=30


def order():
    """Rotate the order within each three-policy block. Each method runs first once per view."""
    for repeat in range(3):
        for j in range(len(VIEWS)):
            view=(j+repeat)%len(VIEWS)
            offset=(repeat+view)%len(MODES)
            sequence=MODES[offset:]+MODES[:offset]
            if view%2:
                sequence=sequence[::-1]
            for rank,mode in enumerate(sequence):
                yield repeat,view,rank,mode


def pending(slots,index,now,mode):
    """Index of next job or None when nothing has arrived. Ties include arrivals."""
    if mode not in MODES or not 0<=index<len(slots) or not isfinite(now) or now<0.:
        raise ValueError('invalid dispatch request')
    if slots[index]/RATE>now:
        return None
    if mode=='latest':
        # Compare nominal arrival times without rounding to the next video slot.
        return bisect_right(slots,now,lo=index,key=lambda s:s/RATE)-1
    return index


def index_frames(folder):
    info=json.loads((folder/'capture.json').read_text())
    end=0
    last=-1
    frames={}
    for s,offset,n,_ in info['frames']:
        if (type(s)!=int or not last<s<480 or type(n)!=int or n<=0 or end!=offset):
            raise ValueError('bad video index')
        frames[s]=(offset,n)
        last=s
        end+=n
    if 0 not in frames or end!=(folder/'frames.mjpg').stat().st_size:
        raise ValueError('missing reference or incorrect stream size')
    return frames


def decode(buffer,row):
    offset,n=row
    pixels=np.frombuffer(buffer,dtype=np.uint8,count=n,offset=offset)
    image=cv2.imdecode(pixels,cv2.IMREAD_COLOR)
    if image is None or image.shape!=(720,1280,3):
        raise ValueError('invalid paired image')
    return image


def run(base,mode,stop):
    """Replay with measured processing time and simulated camera arrivals."""
    a=Eye(base/'0','guarded','fixed')
    b=Eye(base/'1','guarded','registered')
    group=GroupTracker(a.lens,b.lens)
    left=index_frames(base/'0')
    right=index_frames(base/'1')
    available=sorted(left.keys()&right.keys())
    # Keep all query epochs and 40 possible matches per two-second lock window.
    slots=[s for s in available if mode!='stride20' or s%3!=2]
    samples=[]
    index=0
    with (base/'0'/'frames.mjpg').open('rb') as first,(base/'1'/'frames.mjpg').open('rb') as second, \
         mmap.mmap(first.fileno(),0,access=mmap.ACCESS_READ) as first_data, \
         mmap.mmap(second.fileno(),0,access=mmap.ACCESS_READ) as second_data, \
         ThreadPoolExecutor(max_workers=2) as pool:
        if stop():
            raise InterruptedError('stopped')
        start=perf_counter()
        while index<len(slots):
            if samples and len(samples)%15==0 and stop():
                raise InterruptedError('stop requested')
            now=perf_counter()-start
            if now>90.:
                raise TimeoutError('processing the paired pass exceeded 90 seconds')
            job=pending(slots,index,now,mode)
            if job is None:
                sleep(max(0.,slots[index]/RATE-now))
                continue
            s=slots[job]
            index=job+1
            x=decode(first_data,left[s])
            y=decode(second_data,right[s])
            y=cv2.warpPerspective(y,movement(b.lens,s/RATE),(b.lens.w,b.lens.h))
            ready=perf_counter()-start
            future=pool.submit(a.detect,s,x)
            other,valid,reg,detect=b.detect(s,y)
            main,_,_,cost=future.result()
            processed=perf_counter()-start
            output=group.step(s,main,other)
            end=perf_counter()-start
            for record in output:
                if record['prediction'] is not None:
                    record['prediction']=record['prediction'].tolist()
            samples.append(dict(slot=s,available=valid,views=[main,other],group=output,
                        dispatch_s=now,decoded_s=ready,completion_s=end,
                        seconds=[reg,cost,detect,end-processed,end-ready]))
    shot,sky,_=base.name.split('_')
    summary=dict(shot=shot,sky=sky,mode='registered',profile=b.tracker.name,edge=a.lens.w,
                 group=True,epochs=[a.tracker.epochs,b.tracker.epochs])
    result=dict(summary=summary,samples=samples,mode=mode,arrivals=available,
                cameras=dict(cam0=a.meta['cameras']['cam0'],cam1=b.meta['cameras']['cam0']))
    audit(result)
    return result


def audit(result):
    mode=result['mode']
    available=result['arrivals']
    if (mode not in MODES or not available or available[0]!=0
            or any(type(s)!=int or not 0<=s<480 for s in available)
            or available!=sorted(set(available))):
        raise ValueError('invalid exposures')
    slots=[s for s in available if mode!='stride20' or s%3!=2]
    before=0.
    index=0
    for row in result['samples']:
        now,decoded,done=(row[k] for k in ('dispatch_s','decoded_s','completion_s'))
        job=pending(slots,index,now,mode)
        if (job is None or row['slot']!=slots[job] or not before<=now<=decoded<done
                or not isfinite(done) or abs(done-decoded-row['seconds'][-1])>1.e-7):
            raise ValueError('invalid service or dispatch history')
        index=job+1
        before=done
    if not result['samples'] or result['samples'][0]['slot']!=0 or index!=len(slots):
        raise ValueError('incomplete service trace')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pairs',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--limit',type=int,default=36)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.until.tzinfo is None or not 1<=a.limit<=36:
        p.error('choose a deadline with UTC offset and 1 to 36 runs')
    def stop():
        return (any((d/'STOP').exists() for d in [a.output,a.output.parent,*a.stop_dir])
                or datetime.now(timezone.utc)>=a.until)
    if stop():
        raise SystemExit('stopped')
    cv2.setNumThreads(1)
    sources=[a.pairs/(shot+'_'+sky+'_1') for shot,sky in VIEWS]
    inputs=[image_signature(base) for base in sources]
    protocol=dict(study='paced_dispatch_v1',profile='guarded',config=fingerprint(),inputs=inputs,
                  controller=digest(Path(__file__)),rate_hz=RATE,order=[list(x) for x in order()])
    identity=identifier(protocol)
    a.output.mkdir(parents=True,exist_ok=True)
    manifest=a.output/'manifest.json'
    if not manifest.exists():
        write_once(manifest,protocol)
    elif json.loads(manifest.read_text())!=protocol:
        raise ValueError('inputs, implementation or order changed')
    count=0
    for number,(repeat,view,rank,mode) in enumerate(order(),1):
        if stop():
            raise SystemExit('stopped')
        folder=a.output/f'run{number:02}'
        if folder.exists():
            info=json.loads((folder/'complete.json').read_text())
            if (info['protocol']!=identity or info['number']!=number
                    or info['trace']!=digest(folder/'motion.json')):
                raise ValueError('changed output')
            continue
        if count>=a.limit or datetime.now(timezone.utc)+timedelta(minutes=3)>=a.until:
            break
        if shutil.disk_usage(a.output).free<17*1024**3:
            raise OSError('low free space')
        start=datetime.now(timezone.utc).isoformat()
        if image_signature(sources[view])!=inputs[view]:
            raise ValueError('changed replay input')
        record=run(sources[view],mode,stop)
        if stop() or image_signature(sources[view])!=inputs[view]:
            raise InterruptedError('stopped or changed source')
        with TemporaryDirectory(dir=a.output) as tmp:
            stage=Path(tmp)/'stage'
            stage.mkdir()
            with (stage/'motion.json').open('x') as file:
                json.dump(record,file,allow_nan=False,separators=(',',':'))
            write_once(stage/'complete.json',dict(protocol=identity,number=number,start_utc=start,
                       trace=digest(stage/'motion.json')))
            stage.rename(folder)
        count+=1
        print('Completed',number,'of 36',mode,len(record['samples']),'of',len(record['arrivals']),flush=True)


if __name__=='__main__':
    main()
