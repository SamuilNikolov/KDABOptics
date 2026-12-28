"""Evaluate synchronized and recent cross-camera votes on already selected optical tracks."""
import argparse
from collections import defaultdict,deque
import csv
from datetime import datetime,timezone
from hashlib import file_digest
import json
from math import atan2,degrees,isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from .live_delivery import select_motion
from .wing_trials import vote

# Every rule requires a fresh vote. History is for corroboration only.
RULES=('either','a','b','both','repeat','other_view','separated5','separated10','changed')
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE takes(cohort TEXT,take INTEGER,config TEXT,weather TEXT,profile TEXT,
 aircraft TEXT,start_s REAL,source_sha256 TEXT,output_sha256 TEXT,seed_hex TEXT,
 PRIMARY KEY(cohort,take)) WITHOUT ROWID;
CREATE TABLE evidence(cohort TEXT,take INTEGER,tick INTEGER,t_s REAL,support TEXT,
 first_vote TEXT,second_vote TEXT,first_aspect_deg REAL,second_aspect_deg REAL,
 PRIMARY KEY(cohort,take,tick),FOREIGN KEY(cohort,take) REFERENCES takes) WITHOUT ROWID;
CREATE TABLE releases(cohort TEXT,take INTEGER,tick INTEGER,rule TEXT,answer TEXT,
 reason TEXT,witness_eye INTEGER,witness_s REAL,separation_deg REAL,
 PRIMARY KEY(cohort,take,tick,rule),FOREIGN KEY(cohort,take,tick) REFERENCES evidence) WITHOUT ROWID;
CREATE VIEW scored AS SELECT * FROM takes JOIN evidence USING(cohort,take)
    JOIN releases USING(cohort,take,tick);
"""


def digest(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def aspect(prediction,eye):
    """Horizontal observer bearing relative to optical ground course, not airframe yaw."""
    p,v=prediction
    x,y=eye[0]-p[0],eye[1]-p[1]
    if not all(isfinite(z) for z in (x,y,*v[:2])):
        raise ValueError('invalid optical geometry')
    if x*x+y*y<1. or v[0]*v[0]+v[1]*v[1]<8.**2:
        return None
    return degrees(atan2(v[0]*y-v[1]*x,v[0]*x+v[1]*y))


def separation(a,b):
    return None if a is None or b is None else abs((a-b+180.)%360.-180.)


def release(history,s,votes,angles,rule):
    if rule not in RULES:
        raise ValueError('unknown evidence rule')
    def simple(label,reason):
        return label,reason,None,None,None
    if rule in ('a','b'):
        answer=votes[int(rule=='b')]
        return simple(answer,'single' if answer else 'empty')
    answer=vote(*votes)
    if answer is None:
        return simple(None,'conflict' if any(votes) else 'empty')
    if rule=='either':
        return simple(answer,'direct')
    if rule=='both':
        return simple(answer if all(votes) else None,'agreement' if all(votes) else 'one_eye')
    if any(label!=answer for _,_,label,_ in history):
        return simple(None,'recent_conflict')
    # The most recent witness meeting all constraints wins. The calling code saves
    # the full observations, so more than one possible witness can be audited.
    for t,j,label,angle in reversed(history):
        for i,current in enumerate(votes):
            if not current or (i==j and s==t):
                continue
            turn=separation(angles[i],angle)
            if rule=='repeat':
                keep=s>t
            elif rule=='changed':
                keep=s-t>=2 and i==j and turn is not None and turn>=1.
            else:
                minimum={'other_view':0.,'separated5':5.,'separated10':10.}[rule]
                keep=i!=j and (not minimum or turn is not None and turn>=minimum)
            if keep:
                return answer,'corroborated',j,(s-t)/10.,turn
    return simple(None,'no_witness')


def rules(series):
    history=deque()
    for n,(tick,t,visible,votes,angles) in enumerate(series):
        if (tick!=n or abs(t-1.5-tick/10.)>1.e-7 or not isfinite(t)
                or len(votes)!=2 or len(angles)!=2):
            raise ValueError('invalid epoch')
        if not visible:
            history.clear()
            for rule in RULES:
                yield tick,rule,None,'missing',None,None,None
            continue
        while history and tick-history[0][0]>7:
            history.popleft()
        for j,label in enumerate(votes):
            if label:
                history.append((tick,j,label,angles[j]))
        for rule in RULES:
            yield tick,rule,*release(history,tick,votes,angles,rule)


def evidence(record,states):
    traces=defaultdict(dict)
    frames={}
    for r in record['samples']:
        slot=r['slot']
        frames[slot]=r
        for o in r['group']:
            pred=o['prediction']
            traces[tuple(o['key'])][slot]=dict(prediction=None if pred is None else np.array(pred))
    key,first=select_motion(traces)
    eyes=[record['cameras']['cam'+str(i)]['enu'] for i in (0,1)]
    for tick,t,status,group in states:
        slot=45+tick*3
        row=frames.get(slot)
        pred=None if first is None or slot<first else traces[key].get(slot,{}).get('prediction')
        if (pred is None)!=(status=='missing'):
            raise ValueError('selection differs from matched study')
        if pred is None:
            yield tick,t,status,(None,None),(None,None)
            continue
        output=next(q for q in row['group'] if tuple(q['key'])==key)
        names=(None,None)
        if output['matched']:
            names=tuple(next(d['model'] for d in side if d['track']==k)
                        for side,k in zip(row['views'],key,strict=True))
        if vote(*names)!=group or group!=output['label']:
            raise ValueError('recovered per-eye votes do not reproduce the group')
        yield tick,t,status,names,tuple(aspect(pred,eye) for eye in eyes)


def transfer(db,out,paths,signatures,stop):
    for cohort,take,config,sky,arm,actor,start,source,seed in db.execute("""
      SELECT cohort,take_id,config,sky,profile,aircraft,start_s,source_sha256,seed_hex
      FROM cells ORDER BY cohort,take_id"""):
        stop()
        if arm not in ('guarded','bundled'):
            raise ValueError('unrecognized detector')
        # Only use stored hashes to locate a take. Do not construct paths from SQL fields.
        folder=paths[cohort,source]
        path=folder/arm/'motion.json'
        outputs=json.loads((folder/'pair.json').read_text())
        if (outputs['input_sha256']!=source or digest(path)!=outputs['outputs'][arm]
                or signatures[cohort,take]!=outputs['outputs'][arm]):
            raise ValueError('different model outputs')
        record=json.loads(path.read_bytes())
        m=record['summary']
        if (m['shot'],m['sky'],m['profile'])!=(config,sky,dict(guarded='Guarded 811',bundled='Silhouette')[arm]):
            raise ValueError('recording mismatch')
        states=db.execute("""SELECT tick,t_s,status,vote FROM epochs WHERE cohort=? AND take_id=?
                             ORDER BY tick""",(cohort,take))
        series=list(evidence(record,states))
        if len(series)!=131:
            raise ValueError('wrong exposure schedule')
        out.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?)',
                 (cohort,take,config,sky,arm,actor,start,source,outputs['outputs'][arm],seed))
        out.executemany('INSERT INTO evidence VALUES (?,?,?,?,?,?,?,?,?)',
            ((cohort,take,tick,t,status,*votes,*angles) for tick,t,status,votes,angles in series))
        stream=((tick,t,status!='missing',votes,angles) for tick,t,status,votes,angles in series)
        out.executemany('INSERT INTO releases VALUES (?,?,?,?,?,?,?,?,?)',
                        ((cohort,take,*r) for r in rules(stream)))

def series_index(source,folder,cohort,meta):
    if digest(source)!=meta['sha256'][cohort]:
        raise ValueError('source database mismatch')
    manifest=json.loads((folder/'manifest.json').read_text())
    if manifest!=meta['sources'][cohort]['replay']:
        raise ValueError('different settings')
    paths={}
    for file in folder.glob('*/pair.json'):
        data=json.loads(file.read_text())
        key=(cohort,data['input_sha256'])
        if key in paths:
            raise ValueError('ambiguous source')
        paths[key]=file.parent
    source_db=sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        hashes={(cohort,i):key for i,key in source_db.execute('SELECT id,input_sha256 FROM takes')}
    finally:
        source_db.close()
    return paths,hashes


def summary(db):
    db.row_factory=sqlite3.Row
    groups=defaultdict(list)
    for r in db.execute('SELECT * FROM scored ORDER BY cohort,take,tick,rule'):
        for name in ('all','primary'):
            if name=='primary' and not (15<=r['tick']<=125 and r['tick']%10==5):
                continue
            groups[name,r['profile'],r['rule'],'all','all'].append(r)
            groups[name,r['profile'],r['rule'],'weather',r['weather']].append(r)
            groups[name,r['profile'],r['rule'],'type',r['aircraft']].append(r)
            if r['aircraft'] in ('DA42','DA62'):
                groups[name,r['profile'],r['rule'],'diamonds',r['weather']].append(r)
    for (schedule,profile,rule,group,value),rows in sorted(groups.items()):
        supported=[r for r in rows if r['support']=='supported']
        calls=[r for r in supported if r['answer']]
        errors=[r for r in calls if r['answer']!=r['aircraft']]
        swaps=[r for r in errors if {r['answer'],r['aircraft']}=={'DA42','DA62'}]
        def passages(items):
            return len({(r['aircraft'],r['start_s']) for r in items})
        yield dict(schedule=schedule,profile=profile,rule=rule,grouping=group,value=value,
                   recordings=len({r['source_sha256'] for r in rows}),passages=passages(rows),
                   samples=len(rows),supported=len(supported),no_position=len(rows)-len(supported),
                   abstained=len(supported)-len(calls),correct=len(calls)-len(errors),wrong=len(errors),
                   swaps=len(swaps),other_errors=len(errors)-len(swaps),affected_passages=passages(errors),
                   swap_passages=passages(swaps),both_voted=sum(bool(r['first_vote'] and r['second_vote'])
                                                               for r in supported),
                   disagreements=sum(bool(r['first_vote'] and r['second_vote']
                                          and r['first_vote']!=r['second_vote']) for r in supported))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('grid','original_db','original','new_db','new','output','report'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',action='append',default=[],type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if (a.output.exists() or a.report.exists() or a.output.suffix!='.sqlite' or a.report.suffix!='.csv'
            or a.until and a.until.tzinfo is None):
        p.error('use a fresh SQLite database and summary, and include a UTC offset for any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [a.output.parent,*a.stop_dir])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        path=Path(tmp)/'trial.sqlite'
        out=sqlite3.connect(path)
        db=sqlite3.connect(a.grid.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            out.executescript('PRAGMA foreign_keys=ON;PRAGMA user_version=2;'+DDL)
            meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM metadata')}
            if meta['protocol']!='weather_crossover_v1':
                raise ValueError('wrong optical study')
            paths={}
            signatures={}
            for cohort in ('original','new'):
                bases,hashes=series_index(getattr(a,cohort+'_db'),getattr(a,cohort),cohort,meta)
                paths.update(bases)
                signatures.update(hashes)
            info=dict(protocol='view_votes_v2',source_sha256=digest(a.grid),
                      created_utc=datetime.now(timezone.utc).isoformat(),source_metadata=meta,
                      implementation={name:digest(Path(__file__).with_name(name+'.py'))
                                      for name in ('view_votes','live_delivery','wing_trials')},
                      methods=RULES,horizon_s=.7)
            out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            transfer(db,out,paths,signatures,stop)
            stop()
            if (out.execute('SELECT count(*) FROM releases').fetchone()[0]!=110*131*len(RULES)
                    or out.execute('PRAGMA integrity_check').fetchone()!=('ok',)
                    or out.execute('PRAGMA foreign_key_check').fetchone()
                    or digest(a.grid)!=info['source_sha256']):
                raise ValueError('incomplete records')
            out.commit()
            rows=list(summary(out))
        finally:
            db.close()
            out.close()
        stop()
        if a.output.exists():
            raise FileExistsError(a.output)
        path.rename(a.output)
    with a.report.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    print('Verified both eye labels and released',len(rows),'summaries')


if __name__=='__main__':
    main()
