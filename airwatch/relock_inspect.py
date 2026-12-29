"""Inspect every unique released proposal on the separate arrival recording."""
import argparse
from collections import Counter,defaultdict
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest


def catalog(db):
    samples=defaultdict(list)
    for r in db.execute("""SELECT region,frame,x1,y1,x2,y2 FROM observations WHERE frame>
             (SELECT min(frame) FROM observations) AND spacing_px IS NOT NULL ORDER BY frame,region"""):
        region,frame,*coords=r
        samples[frame,*coords].append(region)
    return [(i,entry,regions) for i,(entry,regions) in enumerate(samples.items(),1)]


def sheets(db,clip,out,items,stop_dirs):
    import cv2
    import numpy as np
    import psutil
    from .relock_transfer import frames
    if digest(clip)!=json.loads(db.execute("SELECT value FROM meta WHERE key='source'").fetchone()[0]):
        raise ValueError('input mismatch')
    def stop():
        if (any((d/'STOP').exists() for d in stop_dirs) or psutil.virtual_memory().available<384*2**20):
            raise InterruptedError('stop requested or low memory')
    cv2.setNumThreads(1)
    out.mkdir(exist_ok=False)
    by=defaultdict(list)
    for i,(frame,*coords),_ in items:
        by[frame].append((i,*coords))
    if not by:
        return
    page=np.zeros((5*150,4*300,3),np.uint8)
    for frame,img in frames(clip,by,stop):
        for i,x,y,u,v in by[frame]:
            size=max(300,round((u-x)*1.9))
            l=min(max(round((x+u-size)/2),0),1280-size)
            t=min(max(round((y+v-size*.45)/2),0),720-round(size*.45))
            src=img[t:t+round(size*.45),l:l+size].copy()
            for a,b in ((x,y),(u,v)):
                cv2.circle(src,(round(a-l),round(b-t)),max(6,round((u-x)*.13)),
                           (0,245,240),1,cv2.LINE_AA)
            row=((i-1)%20)//4*150
            col=(i-1)%4*300
            page[row+15:row+150,col:col+300]=cv2.resize(src,(300,135),interpolation=cv2.INTER_AREA)
            cv2.putText(page,str(i),(col+7,row+12),0,.43,(240,240,240),1,cv2.LINE_AA)
            if i%20==0 or i==len(items):
                ok,image=cv2.imencode('.jpg',page,[cv2.IMWRITE_JPEG_QUALITY,96])
                if not ok:
                    raise ValueError('failed to generate review')
                with (out/f'page-{(i-1)//20+1}.jpg').open('xb') as f:
                    f.write(image.tobytes())
                page.fill(0)


def outcomes(db,items,checks):
    verdict={}
    for row in checks:
        k=int(row['item'])
        if k in verdict or row['verdict'] not in ('both','wrong','uncertain'):
            raise ValueError('invalid review')
        verdict[k]=row['verdict']
    if set(verdict)!={i for i,_,_ in items}:
        raise ValueError('incomplete review')
    marks={(region,e[0]):verdict[i] for i,e,regions in items for region in regions}
    raw=defaultdict(Counter)
    for region,frame,scene,method,state,emit in db.execute("""SELECT * FROM decisions
                                  WHERE frame>(SELECT min(frame) FROM observations)"""):
        r=raw[region,scene,method]
        r['scheduled']+=1
        r['emitted']+=emit
        if emit:
            label=marks[region,frame]
            r[label]+=1
            if state=='restarted':
                r['restarted']+=1
                r['start_'+label]+=1
        else:
            r[state]+=1
    fields=('scheduled','emitted','both','wrong','uncertain','restarted','start_both','start_wrong',
            'start_uncertain','absent','ambiguous','weak','masked','lost_lock','pending','scale_rejected')
    for (region,scene,method),r in sorted(raw.items()):
        if r['scheduled']!=r['emitted']+sum(r[k] for k in fields[9:]):
            raise ValueError('unaccounted decision')
        yield dict(region=region,scene=scene,method=method,**{k:r[k] for k in fields})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('study','source','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.output.exists():
        p.error('fresh path required')
    db=sqlite3.connect(a.study.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='relock_transfer_v1':
            raise ValueError('incorrect study')
        items=catalog(db)
        print('Unique proposals',len(items))
        if a.source.suffix=='.webm':
            sheets(db,a.source,a.output,items,[a.study.parent,*a.stop_dir])
            return
        if a.output.suffix!='.csv':
            p.error('use a CSV summary')
        with a.source.open(newline='') as f:
            rows=list(outcomes(db,items,csv.DictReader(f,strict=True)))
    finally:
        db.close()
    info=dict(version=1,study=digest(a.study),review=digest(a.source),code=digest(Path(__file__)),
              items=items,created=datetime.now(timezone.utc).isoformat())
    with a.output.with_suffix('.local.json').open('x') as f:
        json.dump(info,f)
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
