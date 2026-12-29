"""Review all extra releases after natural gaps and keep targeted reviews separate."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest


def groups(db):
    def frames(query):
        return {i for i, in db.execute('SELECT frame FROM decisions WHERE '+query)}
    added=frames("scene='natural' AND method='restart' AND emitted=1")-frames(
        "scene='natural' AND method='timeout' AND emitted=1")
    native=frames("scene='natural' AND status='restarted'")
    forced=frames("scene='masked' AND status='restarted'")-native
    errors=frames("scene='natural' AND method='direct' AND normalized_error>.12")
    marked=frames("scene='natural' AND method='restart' AND normalized_error IS NOT NULL")
    return dict(extra=added,extra_sampled=added&marked,natural_starts=native,
                mask_only_starts=forced,direct_flagged=errors)


def review(sets,labels):
    verdict={}
    for row in labels:
        frame=int(row['frame'])
        if frame in verdict or row['verdict'] not in ('both','wrong','uncertain'):
            raise ValueError('duplicate frame or bad verdict')
        verdict[frame]=row['verdict']
    if set(verdict)!=set.union(*sets.values()):
        raise ValueError('expected the complete review union')
    for tag,frames in sets.items():
        counts=Counter(verdict[i] for i in frames)
        yield dict(subset=tag,reviewed=len(frames),both=counts['both'],
                   wrong=counts['wrong'],uncertain=counts['uncertain'])


def contacts(db,clip,path,targets,stop_dirs):
    """Write a local marked contact sheet. Never include it with aggregate results."""
    import cv2
    import numpy as np
    import psutil
    if path.suffix!='.jpg' or path.exists():
        raise ValueError('fresh JPEG required')
    source=json.loads(db.execute("SELECT value FROM meta WHERE key='source'").fetchone()[0])
    if digest(clip)!=source or not 0<len(targets)<=90:
        raise ValueError('wrong source or unexpected review size')
    cv2.setNumThreads(1)
    sheet=np.zeros((((len(targets)+2)//3)*240,1620,3),np.uint8)
    cap=cv2.VideoCapture(str(clip),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        j=0
        for i in range(max(targets)+1):
            if i%30==0 and (any((d/'STOP').exists() for d in [path.parent,*stop_dirs])
                            or psutil.virtual_memory().available<384*2**20):
                raise InterruptedError('stopped or low memory')
            if not cap.grab():
                raise ValueError('short clip')
            if i not in targets:
                continue
            ok,image=cap.retrieve()
            if not ok or image.shape!=(1080,1920,3):
                raise ValueError('bad image')
            cell=cv2.resize(image[300:740,440:1520],(540,220),interpolation=cv2.INTER_AREA)
            x,y,u,v=db.execute("SELECT x1,y1,x2,y2 FROM observations WHERE frame=?",(i,)).fetchone()
            for a,b in [(x,y),(u,v)]:
                cv2.circle(cell,(round((a-440)/2),round((b-300)/2)),15,(0,230,255),2,cv2.LINE_AA)
            ix,iy=j%3*540,j//3*240
            sheet[iy+20:iy+240,ix:ix+540]=cell
            cv2.putText(sheet,str(i),(ix+6,iy+15),0,.48,(230,230,230),1,cv2.LINE_AA)
            j+=1
    finally:
        cap.release()
    ok,result=cv2.imencode('.jpg',sheet)
    if not ok or j!=len(targets):
        raise ValueError('incomplete grid')
    with path.open('xb') as out:
        out.write(result.tobytes())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.output.exists() or a.output.suffix not in ('.jpg','.csv'):
        p.error('provide a new sheet or summary path')
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='relock_v1':
            raise ValueError('wrong database')
        sets=groups(db)
        if a.output.suffix=='.jpg':
            contacts(db,a.source,a.output,set.union(*sets.values()),[a.database.parent,*a.stop_dir])
            return
        with a.source.open(newline='') as f:
            rows=list(review(sets,csv.DictReader(f,strict=True)))
    finally:
        db.close()
    meta=a.output.with_suffix('.local.json')
    with meta.open('x') as f:
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),
            code=digest(Path(__file__)),database=digest(a.database),labels=digest(a.source),
            groups={k:sorted(v) for k,v in sets.items()}),f,indent=2)
    with a.output.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    main()
