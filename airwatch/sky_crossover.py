"""Cross both recognition profiles with five weather recipes at fixed camera configurations."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
from itertools import combinations
import json
from pathlib import Path
import sqlite3
from statistics import mean
from tempfile import TemporaryDirectory

from .analysis_store import encode,validate
from .coverage_grid import SHOTS,SKIES,layout
from .paired_store import PROFILES,audit
from .reserve_protocol import digest,identifier

PLAN=Path(__file__).resolve().parents[1]/'docs'/'metrics'/'weather_layout.csv'
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE cells(cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,profile TEXT,
 aircraft TEXT,start_s REAL,seed_hex TEXT,common_frames INTEGER,profile_order INTEGER,
 source_sha256 TEXT,pose_sha256 TEXT,truth_sha256 TEXT,inputs_sha256 TEXT,
 PRIMARY KEY(cohort,take_id),UNIQUE(config,sky,profile)) WITHOUT ROWID;
CREATE TABLE epochs(cohort TEXT,take_id INTEGER,tick INTEGER,t_s REAL,status TEXT,vote TEXT,
 along_m REAL,vertical_m REAL,speed_mps REAL,
 PRIMARY KEY(cohort,take_id,tick),FOREIGN KEY(cohort,take_id) REFERENCES cells) WITHOUT ROWID;
CREATE TABLE draws(cohort TEXT,take_id INTEGER,draw INTEGER,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(cohort,take_id,draw),FOREIGN KEY(cohort,take_id) REFERENCES cells) WITHOUT ROWID;
CREATE VIEW optical AS SELECT * FROM cells JOIN epochs USING(cohort,take_id);
CREATE VIEW radio AS SELECT * FROM cells JOIN draws USING(cohort,take_id);
"""


def plan(path=PLAN):
    with path.open(newline='') as f:
        rows=list(csv.DictReader(f,strict=True))
    original={(r['trajectory'],r['weather']) for r in rows if r['recorded']=='1'}
    if rows!=[{k:str(v) for k,v in row.items()} for row in layout(original)]:
        raise ValueError('acquisition plan changed')
    return {(r['trajectory'],r['weather']):(r['aircraft'],'original' if r['recorded']=='1' else 'new')
            for r in rows}


def pose(cameras):
    # Exposure adapts to the scene. Every geometric and other recorded sensor
    # field has to match exactly, including the noise key.
    fields=json.loads(cameras)
    if set(fields)!={'cam0','cam1'}:
        raise ValueError('wrong camera set')
    for camera in fields.values():
        del camera['ev']
    return identifier(fields)


def transfer(db,out,cohort,expected):
    validate(db)
    audit(db,sum(c==cohort for _,c in expected.values()))
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM metadata')}
    if meta['study']!='paired_models_v1':
        raise ValueError('wrong model study')
    for t,shot,sky,arm,actor,seed,n,order,source,cams in db.execute("""
      SELECT id,trajectory,weather,profile,aircraft,seed_hex,frames_processed,run_order,
      s.input_sha256,camera_json FROM takes t JOIN source_pairs s ON id=take_id ORDER BY id"""):
        if expected[shot,sky]!=(actor,cohort) or arm not in PROFILES:
            raise ValueError('configuration in the wrong acquisition cohort')
        truth=identifier(list(db.execute("""SELECT tick,t_s,truth_e_m,truth_n_m,truth_u_m,
           truth_ve_mps,truth_vn_mps,truth_vu_mps FROM states WHERE take_id=? ORDER BY tick""",(t,))))
        inputs=identifier(list(db.execute("""SELECT draw,packet,tick,snapshot_s,delivered,age_true_s,
           exposure_minus_snapshot_s,frame_reading_s,age_reading_s,change_reading_s,noise_e_m,
           noise_n_m,noise_u_m FROM observations WHERE take_id=? ORDER BY draw,packet""",(t,))))
        out.execute('INSERT INTO cells VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (cohort,t,shot,sky,arm,actor,SHOTS[shot][0],seed,n,order,source,pose(cams),truth,inputs))
        epochs=db.execute("""SELECT tick,t_s,status,predicted_type,along_error_m,height_error_m,
            along_speed_error_mps FROM states WHERE take_id=? ORDER BY tick""",(t,))
        out.executemany('INSERT INTO epochs VALUES (?,?,?,?,?,?,?,?,?)',
                        ((cohort,t,*r) for r in epochs))
        trials=db.execute("""SELECT a.draw,a.decision,b.decision,c.decision FROM outcomes a
          JOIN outcomes b USING(take_id,draw,method) JOIN outcomes c USING(take_id,draw,method)
          WHERE a.take_id=? AND a.method='paired' AND a.onset='none' AND a.shift_m=0
          AND b.onset='full' AND b.shift_m=-40 AND c.onset='full' AND c.shift_m=40 ORDER BY a.draw""",(t,))
        out.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?)',((cohort,t,*r) for r in trials))
    return meta


def verify(out):
    for table,n in [('cells',1),('epochs',131),('draws',256)]:
        if out.execute(f'SELECT count(*) FROM {table}').fetchone()[0]!=len(SHOTS)*len(SKIES)*len(PROFILES)*n:
            raise ValueError('missing grid data')
    for query in (
        """SELECT 1 FROM cells GROUP BY config HAVING count(DISTINCT pose_sha256)!=1
          OR count(DISTINCT seed_hex)!=1 OR count(DISTINCT truth_sha256)!=1
          OR count(DISTINCT inputs_sha256)!=1""",
        'SELECT 1 FROM cells GROUP BY config,sky HAVING count(DISTINCT source_sha256)!=1',
        'SELECT 1 FROM cells GROUP BY source_sha256 HAVING count(*)!=2',
        """SELECT 1 FROM epochs GROUP BY cohort,take_id HAVING count(*)!=131
            OR min(tick)!=0 OR max(tick)!=130 OR max(abs(t_s-1.5-tick*.1))>1.e-8""",
        'SELECT 1 FROM draws GROUP BY cohort,take_id HAVING count(*)!=256 OR min(draw)!=0 OR max(draw)!=255',
        'PRAGMA foreign_key_check'):
        if out.execute(query).fetchone():
            raise ValueError('weather matching failed '+query)


def comparable(meta):
    ref={k:v for k,v in meta.items() if k not in ('created_utc','replay')}
    ref['replay']={k:v for k,v in meta['replay'].items() if k!='order_sha256'}
    return ref


def build(paths,target):
    if target.exists() or target.suffix!='.sqlite':
        raise ValueError('choose a fresh local .sqlite file')
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage=Path(tmp)/'grid.sqlite'
        out=sqlite3.connect(stage)
        try:
            out.executescript('PRAGMA user_version=1; PRAGMA foreign_keys=ON;'+DDL)
            expected=plan()
            metadata={}
            hashes={}
            for cohort,path in paths.items():
                hashes[cohort]=digest(path)
                source=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
                try:
                    metadata[cohort]=transfer(source,out,cohort,expected)
                finally:
                    source.close()
                if digest(path)!=hashes[cohort]:
                    raise ValueError('source changed')
            if comparable(metadata['new'])!=comparable(metadata['original']):
                raise ValueError('different replay protocols')
            info=dict(protocol='weather_crossover_v1',sha256=hashes,sources=metadata,
                      created_utc=datetime.now(timezone.utc).isoformat(),layout=digest(PLAN),
                      implementation=digest(Path(__file__)))
            out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in info.items()])
            verify(out)
            out.commit()
        finally:
            out.close()
        if target.exists():
            raise FileExistsError(target)
        stage.rename(target)

def supported(r):
    return r['status']=='supported'


def mae(group,key):
    if group:
        return round(mean(abs(r[key]) for r in group),5)
    return None


def balanced_rate(rows,fn):
    groups=defaultdict(list)
    for r in rows:
        groups[r['aircraft']].append(int(fn(r)))
    return round(100.*mean(mean(items) for items in groups.values()),4)


def score(epochs,trials):
    chosen=[r for r in epochs if supported(r)]
    issued=[r for r in chosen if r['vote'] is not None]
    hit=lambda r:supported(r) and r['vote']==r['aircraft']
    plus=lambda r:r['plus40']=='ahead'
    return dict(configurations=len({r['config'] for r in epochs}),
                passages=len({(r['aircraft'],r['start_s']) for r in epochs}),
                types=len({r['aircraft'] for r in epochs}),scheduled=len(epochs),positions=len(chosen),
                unsupported=sum(r['status']=='unsupported' for r in epochs),
                missing=sum(r['status']=='missing' for r in epochs),
                along_mae_m=mae(chosen,'along_m'),vertical_mae_m=mae(chosen,'vertical_m'),
                speed_mae_mps=mae(chosen,'speed_mps'),outside20=sum(abs(r['along_m'])>20 for r in chosen),
                issued=len(issued),correct=sum(hit(r) for r in issued),
                diamond_swaps=sum({r['vote'],r['aircraft']}=={'DA42','DA62'} for r in issued),
                draws=len(trials),usable=sum(r['control'] in ('inside','unresolved','ahead','behind') for r in trials),
                false_direction=sum(r['control'] in ('ahead','behind') for r in trials),
                minus40=sum(r['minus40']=='behind' for r in trials),plus40=sum(plus(r) for r in trials),
                balanced_position_pct=balanced_rate(epochs,supported),
                balanced_correct_pct=balanced_rate(epochs,hit),balanced_plus40_pct=balanced_rate(trials,plus))


def contrast(states,trials):
    out={}
    for key,group,ok in (
            ('positions',states,supported),
            ('correct',states,lambda r:supported(r) and r['vote']==r['aircraft']),
            ('plus40',trials,lambda r:r['plus40']=='ahead'),
            ('minus40',trials,lambda r:r['minus40']=='behind')):
        a=sum(ok(x) for x,y in group)
        b=sum(ok(y) for x,y in group)
        both=sum(ok(x) and ok(y) for x,y in group)
        for suffix,total in [('both',both),('lost',a-both),('gained',b-both),('neither',len(group)-a-b+both)]:
            out[key+'_'+suffix]=total
    common=[(a,b) for a,b in states if supported(a) and supported(b)]
    for name,num in [('before',0),('after',1)]:
        for measure in ('along_m','speed_mps','vertical_m'):
            out[name+'_mae_'+measure]=mae([r[num] for r in common],measure)
    return out


def tables(db):
    db.row_factory=sqlite3.Row
    by_sky=[]
    paired=[]
    for arm in PROFILES:
        eyes={}
        calls={}
        for sky in SKIES:
            eyes[sky]={(r['config'],r['tick']):r for r in db.execute("""SELECT * FROM optical
                    WHERE profile=? AND sky=? AND tick BETWEEN 15 AND 125 AND tick%10=5""",(arm,sky))}
            calls[sky]={(r['config'],r['draw']):r for r in db.execute(
                'SELECT * FROM radio WHERE profile=? AND sky=?',(arm,sky))}
            for grouping,k in [('all','all'),('cohort','original'),('cohort','new'),
                               *(('config',c) for c in sorted(SHOTS))]:
                def include(r):
                    return grouping=='all' or r[grouping]==k
                rows=[r for r in eyes[sky].values() if include(r)]
                histories=[r for r in calls[sky].values() if include(r)]
                if rows:
                    by_sky.append(dict(profile=arm,weather=sky,grouping=grouping,value=k,
                                       **score(rows,histories)))
        for a,b in combinations(SKIES,2):
            def join(table):
                if table[a].keys()!=table[b].keys():
                    raise ValueError('incomplete crossing')
                return [(v,table[b][i]) for i,v in table[a].items()]
            optical=join(eyes)
            radio=join(calls)
            for c in ('all',*sorted(SHOTS)):
                group=[pair for pair in optical if c=='all' or pair[0]['config']==c]
                trials=[pair for pair in radio if c=='all' or pair[0]['config']==c]
                paired.append(dict(profile=arm,before=a,after=b,config=c,
                    cohort_changes=sum(x['cohort']!=y['cohort'] for x,y in group)//12,
                    scheduled=len(group),draws=len(trials),**contrast(group,trials)))
    return by_sky,paired


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path)
    p.add_argument('new',type=Path)
    p.add_argument('database',type=Path)
    p.add_argument('prefix',type=Path)
    a=p.parse_args()
    paths=[a.prefix.with_name(a.prefix.name+'_'+k+'.csv') for k in ('scores','contrasts')]
    if any(path.exists() for path in paths):
        p.error('choose a fresh summary prefix')
    build(dict(original=a.original,new=a.new),a.database)
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        for path,rows in zip(paths,tables(db),strict=True):
            with path.open('x',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
                w.writeheader()
                w.writerows(rows)
            print('Verified',len(rows),'groups')
    finally:
        db.close()


if __name__=='__main__':
    main()
