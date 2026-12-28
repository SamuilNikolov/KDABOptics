"""Score complete, matched fixed and cropped controls on the archived detector and 1 Hz schedule."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from . import fixed_controls
from .analysis_export import states,metadata
from .analysis_store import encode
from .moving_audit import selected,replay,px
from .queue_deadlines import compare
from .reserve_protocol import digest,identifier
from .view_votes import evidence

MODES=('fixed','trim','registered')
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources(sha TEXT PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,
 sky TEXT,aircraft TEXT,start_s REAL,seed_hex TEXT, UNIQUE(cohort,take_id));
CREATE TABLE runs(sha TEXT REFERENCES sources,mode TEXT,trace_sha TEXT,job INTEGER,
 frames INTEGER,available INTEGER,a_changed INTEGER,PRIMARY KEY(sha,mode)) WITHOUT ROWID;
CREATE TABLE states(sha TEXT,mode TEXT,tick INTEGER,t_s REAL,status TEXT,vote TEXT,a_vote TEXT,
 b_vote TEXT,a_aspect_deg REAL,b_aspect_deg REAL,along_m REAL,vertical_m REAL,speed_mps REAL,
 PRIMARY KEY(sha,mode,tick),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE draws(sha TEXT,mode TEXT,draw INTEGER,early INTEGER,late INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(sha,mode,draw),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE VIEW optical AS SELECT * FROM sources JOIN states USING(sha);
CREATE VIEW radio AS SELECT * FROM sources JOIN draws USING(sha);
"""


def paired_rows(source,cohort,take,key,mode,record):
    m=record['summary']
    fleet,start,actor,point,_=px.reference(m['shot'])
    def pos(t):
        return point(t+start)
    est=selected(*replay(record),fleet,start,actor)
    axis=px.pair.basis()[0]
    raw=list(states(take,est,pos,axis))
    eyes=list(evidence(record,(r[1:5] for r in raw)))
    optical=[(key,mode,*r[1:5],*eye[3],*eye[4],r[-4],r[-2],r[-1])
             for r,eye in zip(raw,eyes,strict=True)]
    trials=[(key,mode,*r) for r in compare(est,actor,pos,axis)]
    if len(optical)!=131 or len(trials)!=256:
        raise ValueError('incomplete take')
    if mode=='registered':
        ref=source.execute("""SELECT tick,t_s,status,vote,along_m,vertical_m,speed_mps FROM epochs
             WHERE cohort=? AND take_id=? ORDER BY tick""",(cohort,take))
        for r,x in zip(optical,ref,strict=True):
            if r[2:6]!=x[:4]:
                raise ValueError('baseline labels changed')
            np.testing.assert_allclose(np.array(r[-3:],float),np.array(x[-3:],float),atol=1.e-6,
                                       rtol=0.,equal_nan=True)
        ref=source.execute("""SELECT draw,control,minus40,plus40 FROM draws
                WHERE cohort=? AND take_id=? ORDER BY draw""",(cohort,take))
        if any((r[2],*r[-3:])!=x for r,x in zip(trials,ref,strict=True)):
            raise ValueError('different baseline comparison')
    return optical,trials


def paths(root,ref,archive,plan,number):
    """Verify both controls and their original reference before reading classifier votes."""
    key,cohort,shot,sky=ref
    first,second=plan['plan'][number-1:number+1]
    if (first[:2]!=[shot,sky] or second[:2]!=[shot,sky]
            or {first[2],second[2]}!={'fixed','trim'}):
        raise ValueError('unpaired interventions')
    expected=dict((tuple(k),h) for k,h in plan['archived'])[cohort,key]
    path=archive[cohort,key]
    if digest(path)!=expected:
        raise ValueError('registered recording changed')
    original=json.loads(path.read_bytes())
    m=original['summary']
    if (m['shot'],m['sky'],m['mode'],m['profile'])!=(shot,sky,'registered','Guarded 811'):
        raise ValueError('wrong registered profile')
    yield 'registered',0,expected,0,original
    for idx,mode in ((number,first[2]),(number+1,second[2])):
        folder=root/f'job{idx:03}'
        info=json.loads((folder/'complete.json').read_text())
        path=folder/'motion.json'
        if ((info['job'],info['plan'],info['cohort'],info['archived'],info['source'],info['trace'])
                !=(idx,identifier(plan),cohort,expected,key,digest(path))):
            raise ValueError('control changed')
        data=json.loads(path.read_bytes())
        changed=fixed_controls.verify(original,data,mode)
        if changed!=info['first_eye_differences']:
            raise ValueError('first camera drift changed')
        yield mode,idx,info['trace'],changed,data


def build(grid,original,new,control,destination,pilot,stop):
    plan=json.loads((control/'manifest.json').read_text())
    if (plan['study']!='fixed_controls_v1' or plan['grid']!=digest(grid)
            or digest(Path(fixed_controls.__file__))!=plan['controller']):
        raise ValueError('changed input plan')
    archive={}
    for cohort,folder in (('original',original),('new',new)):
        for p in folder.glob('*/pair.json'):
            key=cohort,json.loads(p.read_text())['input_sha256']
            if key in archive:
                raise ValueError('duplicate archived pairs')
            archive[key]=p.parent/'guarded'/'motion.json'
    if destination.exists() or destination.suffix!='.sqlite':
        raise ValueError('choose a fresh local SQLite path')
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/'trial.sqlite'
        source=sqlite3.connect(grid.resolve().as_uri()+'?mode=ro',uri=True)
        out=sqlite3.connect(stage)
        try:
            out.executescript('PRAGMA user_version=1;PRAGMA foreign_keys=ON;'+DDL)
            cells={(r[3],r[4]):r for r in source.execute("""SELECT source_sha256,cohort,take_id,config,
                    sky,aircraft,start_s,seed_hex FROM cells WHERE profile='guarded'""")}
            if (len(cells)!=55 or plan['plan']!=[list(row) for row in fixed_controls.jobs(cells)]):
                raise ValueError('different inputs or order')
            info=metadata(px.pair.basis()[0])
            info.update(study='camera_controls_v1',pilot=pilot,manifest=plan,
                        model_weight_hash=plan['config']['model_sha256'],methods=['paired'],
                        faults=[['none',0],['full',-40],['full',40]],created_utc=datetime.now(timezone.utc).isoformat())
            for module in ('control_audit','view_votes','queue_deadlines'):
                info['implementation_sha256'][module]=digest(Path(__file__).with_name(module+'.py'))
            out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in info.items()])
            count=2 if pilot else 55
            for i in range(count):
                shot,sky,_=plan['plan'][2*i]
                cell=cells[shot,sky]
                key,cohort,take=cell[:3]
                out.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',cell)
                for mode,job,trace,changed,record in paths(control,(key,cohort,shot,sky),archive,plan,2*i+1):
                    stop()
                    samples=record['samples']
                    out.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?)',
                        (key,mode,trace,job,len(samples),sum(r['available'] for r in samples),changed))
                    eyes,trials=paired_rows(source,cohort,take,key,mode,record)
                    out.executemany('INSERT INTO states VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',eyes)
                    out.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',trials)
                print('Checked',i+1,'of',count,flush=True)
            out.commit()
            if (out.execute('PRAGMA integrity_check').fetchone()!=('ok',)
                    or out.execute('PRAGMA foreign_key_check').fetchone()
                    or digest(grid)!=plan['grid']):
                raise ValueError('database integrity or source change')
        finally:
            source.close()
            out.close()
        stop()
        if destination.exists():
            raise FileExistsError(destination)
        stage.rename(destination)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for item in ('grid','original','new','controls','output'):
        p.add_argument(item,type=Path)
    p.add_argument('--pilot',action='store_true',help='first two backlit twins only')
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if a.until and a.until.tzinfo is None:
        p.error('include a UTC offset')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.controls,a.output.parent])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    build(a.grid,a.original,a.new,a.controls,a.output,a.pilot,stop)


if __name__=='__main__':
    main()
