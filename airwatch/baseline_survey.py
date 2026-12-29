"""Choose a hypothetical fixed stereo layout by ray separation alone."""
from pathlib import Path
import argparse
import csv
import json
from datetime import datetime,timezone
import sqlite3

import numpy as np

from .field_scale import digest

LENGTHS=(100,150,200,250,300,350,400,500)


def sweep(rays,length):
    """720p image content is not used. Bearing is clockwise from north."""
    d=np.linalg.norm(rays,axis=1)
    if not (np.isfinite(rays).all() and length>0 and np.min(d)>length):
        raise ValueError('invalid ray locations or baseline length')
    az=np.radians(np.arange(360))
    direction=np.stack([np.sin(az),np.cos(az),np.zeros_like(az)])
    for i in range(0,360,10):
        component=rays@direction[:,i:i+10]
        remaining=np.sqrt(np.maximum(0.,d[:,None]**2-component**2))
        angle=np.degrees(np.arctan2(length*remaining,d[:,None]**2-length*component))
        yield from angle.T


def grid(src,stop):
    if json.loads(src.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='aspect_survey_v1':
        raise ValueError('wrong geometry input')
    targets=[]
    for (idx,cam) in src.execute("SELECT id,camera_a FROM views WHERE baseline='cross' ORDER BY id"):
        pts=np.array(src.execute('SELECT east,north,up FROM geometry WHERE id=? ORDER BY slot',(idx,)).fetchall())
        if pts.shape!=(480,3):
            raise ValueError('missing poses')
        targets.append(pts-json.loads(cam)['eye'])
    if len(targets)!=10:
        raise ValueError('incomplete design')
    rays=np.concatenate(targets)
    for length in LENGTHS:
        stop()
        points=[]
        for azimuth,angles in enumerate(sweep(rays,length)):
            valid=angles>=1.
            points.append(dict(length_m=length,bearing_deg=azimuth,scheduled=len(valid),
                supported=int(valid.sum()),complete_passages=int(valid.reshape(10,480).all(1).sum()),
                minimum_deg=float(angles.min()),median_deg=float(np.median(angles))))
        best=max(points,key=lambda r:r['minimum_deg'])['bearing_deg']
        for r in points:
            r['winner']=int(r['bearing_deg']==best)
            r['neighbor_min_deg']=round(min(points[(r['bearing_deg']+k)%360]['minimum_deg']
                                          for k in range(-5,6)),6)
            for key in ('minimum_deg','median_deg'):
                r[key]=round(r[key],6)
            yield r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('summary',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    def stop():
        if any((f/'STOP').exists() for f in [a.source.parent,*a.stop_dir]):
            raise InterruptedError('stop requested')
    if a.output.suffix!='.csv' or a.summary.suffix!='.csv' or a.output==a.summary or a.output.exists() or a.summary.exists():
        p.error('two fresh CSV files required')
    src=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(grid(src,stop))
    finally:
        src.close()
    winners=[r for r in rows if r['winner']]
    with a.output.with_suffix('.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
            created=datetime.now(timezone.utc).isoformat()),f)
    for path,records in ((a.output,rows),(a.summary,winners)):
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(records)


if __name__=='__main__':
    main()
