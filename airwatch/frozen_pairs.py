"""Freeze original 30 Hz stereo matches and target projections for offline anchor studies."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import time

import numpy as np
import psutil

from .analysis_export import metadata
from .field_scale import digest
from .live_delivery import select_motion
from .live_group_audit import replay
from .moving_audit import px,Q
from .queue_deadlines import baseline
from .view_votes import series_index


DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,trace TEXT,lens TEXT,selected TEXT,
 lock_slot INTEGER,first_slot INTEGER,UNIQUE(cohort,take_id));
CREATE TABLE slots(id INTEGER REFERENCES takes,slot INTEGER,available INTEGER,status TEXT,
 PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE pairs(id INTEGER,slot INTEGER,eye INTEGER,ax REAL,ay REAL,cx REAL,cy REAL,
 width REAL,height REAL,PRIMARY KEY(id,slot,eye),FOREIGN KEY(id,slot) REFERENCES slots) WITHOUT ROWID;
CREATE TABLE targets(id INTEGER,slot INTEGER,eye INTEGER,u REAL,v REAL,visible INTEGER,
 nearby INTEGER,PRIMARY KEY(id,slot,eye),FOREIGN KEY(id,slot,eye) REFERENCES pairs) WITHOUT ROWID;
CREATE VIEW annotations AS SELECT * FROM pairs JOIN targets USING(id,slot,eye);
"""


def timestamp_stop(a):
    limit=time.monotonic()+300.
    while True:
        if (any((d/'STOP').exists() for d in [a.output.parent,*a.stop_dir])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stop requested')
        if shutil.disk_usage(a.output.parent).free<17*1024**3 or time.monotonic()>=limit:
            raise InterruptedError('resource reserve')
        if psutil.virtual_memory().available>=384*1024**2:
            return
        time.sleep(5.)


def create(a,study,files,process):
    """Build a fresh local analysis store. Validate its source identities on both sides."""
    if a.output.exists() or a.output.suffix!='.sqlite' or a.until and a.until.tzinfo is None:
        raise ValueError('fresh SQLite output path and deadline with offset required')
    def stop():
        timestamp_stop(a)
    stop()
    hashes={k:digest(v) for k,v in files.items()}
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        path=Path(tmp)/'archive.sqlite'
        db=sqlite3.connect(path)
        try:
            db.executescript('''PRAGMA user_version=1; PRAGMA foreign_keys=ON;
                PRAGMA temp_store=FILE; CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')
            info=dict(study=study,created_utc=datetime.now(timezone.utc).isoformat(),hashes=hashes)
            db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            process(db,stop)
            db.commit()
            stop()
            if (db.execute('PRAGMA quick_check').fetchone()!=('ok',)
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or hashes!={k:digest(v) for k,v in files.items()}):
                raise ValueError('source change or integrity error')
        finally:
            db.close()
        stop()
        if a.output.exists():
            raise FileExistsError(a.output)
        path.rename(a.output)


def record(db,idx,cell,data,trace,source):
    cohort,take,config,sky,arm,actor,start,seed,sha=cell
    m=data['summary']
    if (m['shot'],m['sky'],m['mode'],m['profile'])!=(config,sky,'registered',
                                {'guarded':'Guarded 811','bundled':'Silhouette'}[arm]):
        raise ValueError('condition mismatch')
    group,streams=replay(data)
    key,first=select_motion(streams)
    obj=group.tracks.get(key)
    matches={} if obj is None else {s:(a,b) for s,a,b in obj.matches}
    lock=None if obj is None else obj.lock_slot
    camera=json.dumps(dict(edge=m['edge'],cameras=data['cameras']))
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (idx,*cell,trace,camera,json.dumps(key),lock,first))
    present={r['slot']:r['available'] for r in data['samples']}
    if len(present)!=len(data['samples']) or set(matches)-present.keys():
        raise ValueError('bad source slots')
    def reason(s):
        if s not in present:
            return 'no_image'
        if key is None:
            return 'no_track'
        if s in matches:
            return 'buffer' if s<lock else 'pair'
        return 'no_match' if present[s] else 'registration'
    db.executemany('INSERT INTO slots VALUES (?,?,?,?)',
        ((idx,s,present.get(s),reason(s)) for s in range(480)))
    frozen=baseline(source,take)[0]
    for j,t in enumerate(Q):
        slot=round(t*30)
        p=None if first is None or slot<first else streams[key].get(slot,{}).get('prediction')
        if p is None:
            if np.isfinite(frozen[j]).any():
                raise ValueError('lost estimate')
        elif not np.allclose(p,frozen[j],rtol=0,atol=1.e-6):
            raise ValueError('prediction differs')
    if not matches:
        return
    if len(matches)!=len(obj.matches) or tuple(matches)!=tuple(sorted(matches)):
        raise ValueError('multiple or reordered matches')
    rows=[(idx,s,i,*r['anchor_px'],*r['center_px'],r['width_px'],r['height_px'])
          for s,views in matches.items() for i,r in enumerate(views)]
    db.executemany('INSERT INTO pairs VALUES (?,?,?,?,?,?,?,?,?)',rows)
    # Only calculate annotations after all tracking and selection is frozen.
    fleet,begin,aircraft,point,_=px.reference(config)
    if begin!=start or aircraft!=actor:
        raise ValueError('different simulation')
    target=point(start+np.array(list(matches))/30.)
    for eye,lens in enumerate(group.lenses):
        track=[(s/30.,views[eye]) for s,views in matches.items()]
        near=px.proximity((lens,track,{}),fleet,start,actor)
        xy,inside=lens.project(target)
        db.executemany('INSERT INTO targets VALUES (?,?,?,?,?,?,?)',
            ((idx,s,eye,float(u),float(v),int(ok),int(good))
             for s,(u,v),ok,good in zip(matches,xy,inside,near,strict=True)))


def collect(a,db,stop):
    db.executescript(DDL)
    grid=sqlite3.connect(a.grid.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in grid.execute('SELECT * FROM metadata')}
        if meta['protocol']!='weather_crossover_v1':
            raise ValueError('wrong grid')
        db.execute("INSERT INTO meta VALUES ('weather',?)",(json.dumps(meta),))
        db.execute("INSERT INTO meta VALUES ('pipeline',?)",(json.dumps(metadata(px.pair.basis()[0])),))
        idx=0
        for cohort,file,folder in [('original',a.original,a.first),('new',a.new,a.second)]:
            paths,signatures=series_index(file,folder,cohort,meta)
            source=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
            try:
                for cell in grid.execute("""SELECT cohort,take_id,config,sky,profile,aircraft,start_s,
                       seed_hex,source_sha256 FROM cells WHERE cohort=? ORDER BY take_id""",(cohort,)):
                    stop()
                    idx+=1
                    path=paths[cohort,cell[-1]]/cell[4]/'motion.json'
                    trace=digest(path)
                    if trace!=signatures[cohort,cell[1]]:
                        raise ValueError('unmatched detector trace')
                    record(db,idx,cell,json.loads(path.read_bytes()),trace,source)
                    if idx%10==0:
                        db.commit()
                        print('Verified',idx,'recordings',flush=True)
            finally:
                source.close()
    finally:
        grid.close()
    if (idx!=110 or db.execute('SELECT count(*) FROM slots').fetchone()[0]!=52800
            or db.execute('SELECT count(*) FROM pairs').fetchone()!=db.execute(
                'SELECT count(*) FROM targets').fetchone()):
        raise ValueError('wrong archive size')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('grid','original','first','new','second','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files=dict(grid=a.grid,original=a.original,new=a.new,code=Path(__file__))
    for key in ('live_group','live_pair','moving_audit','live_delivery','pixel_audit','stereo_stream',
                'queue_deadlines','view_votes','pair_motion','live_group_audit'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'frozen_pairs_v1',files,lambda db,stop:collect(a,db,stop))


if __name__=='__main__':
    main()
