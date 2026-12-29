"""Matched 1 Hz discrepancy replay on recorded KDAB optical estimates and quality screens."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import zlib

import numpy as np

from .distinct_study import read
from .fit_consistency import RULES
from .frozen_pairs import create
from .moving_audit import px,Q
from .receipt_clock import asof
from .rolling_evidence import CHANGE,CODES,N,PRE,decode,marks
from .rolling_study import DRAWS,SEED,randomize
from .screen_vote import SCREENS,SHIFTS,STATUS,actions,project,screen

CLOCKS=('verified','sparse','primary','shared')
ARMS=('legacy',*SCREENS)
DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE schedules(id INTEGER REFERENCES takes,delivery TEXT,ticks BLOB,relative_s BLOB,
 report_m BLOB,PRIMARY KEY(id,delivery)) WITHOUT ROWID;
CREATE TABLE signals(id INTEGER,delivery TEXT,arm TEXT,status BLOB,
 PRIMARY KEY(id,delivery,arm),FOREIGN KEY(id,delivery) REFERENCES schedules) WITHOUT ROWID;
CREATE TABLE votes(id INTEGER,delivery TEXT,arm TEXT,clock TEXT,values_blob BLOB,
 PRIMARY KEY(id,delivery,arm,clock),FOREIGN KEY(id,delivery,arm) REFERENCES signals) WITHOUT ROWID;
"""


def pack(a,dtype):
    return zlib.compress(np.ascontiguousarray(a,dtype=dtype).tobytes(),1)


def unpack(x,shape=(DRAWS,N),dtype='u1'):
    return np.frombuffer(zlib.decompress(x),dtype=dtype).reshape(shape)


def votes(x):
    return unpack(x,(len(SHIFTS),2,DRAWS,PRE+N-CHANGE),'i1')


def original(controls,i,clock):
    out=[]
    for m in SHIFTS:
        event='stable' if not m else 'inside' if abs(m)<20 else 'onset'
        test=controls.execute('SELECT test FROM tests WHERE clock=? AND event=? AND shift_m=?',
                              (clock,event,m)).fetchone()[0]
        rows=list(controls.execute("""SELECT draw,packet_vote,two_of_three FROM confirms
                         WHERE id=? AND test=? ORDER BY draw""",(i,test)))
        if [d for d,_,_ in rows]!=list(range(DRAWS)):
            raise ValueError('wrong control draws')
        out.append(np.stack([decode([r[j] for r in rows]) for j in (1,2)]))
    return np.stack(out)


def measured(src,i,sha,report):
    if src.execute('SELECT source FROM takes WHERE id=?',(i,)).fetchone()!=(sha,):
        raise ValueError('different recording')
    data=list(src.execute("""SELECT draw,j,tick,relative_s,reported_m,status FROM packets
                      WHERE id=? ORDER BY draw,j""",(i,)))
    if [r[:2] for r in data]!=[(d,j) for d in range(DRAWS) for j in range(N)]:
        raise ValueError('unmatched packets')
    indices,relative,radio=np.asarray([r[2:5] for r in data],float).reshape(DRAWS,N,3).transpose(2,0,1)
    np.testing.assert_allclose(radio,report,rtol=0.,atol=1.e-7)
    status=np.asarray([STATUS.index(r[5]) for r in data]).reshape(DRAWS,N)
    return 'timed',np.nan_to_num(indices,nan=-1).astype(int),relative,status


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.grid) as grid,read(a.cues) as cues,read(a.rolling) as src,read(a.controls) as controls:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        g,c,r,d=map(meta,(grid,cues,src,controls))
        own=meta(db)['hashes']
        if (g['study']!='grid_fit_v1' or c['study']!='cue_direction_v1' or
              r['study']!='rolling_study_v1' or d['study']!='distinct_reports_v1'
              or d['hashes']['source']!=own['rolling'] or g['hashes']['source']!=own['cues']
              or g['rules']!=list(map(list,RULES)) or r['settings']['seed']!=SEED
              or any(own[k]!=r['hashes'][k] for k in
                     ('rolling_study','rolling_evidence','receipt_clock','moving_audit','flight'))
              or any(own[k]!=d['hashes'][k] for k in ('distinct_reports','transition_clock'))):
            raise ValueError('unaligned studies')
        axis=np.array(r['settings']['axis'])
        np.testing.assert_allclose(axis,c['rules']['axis'],rtol=0.,atol=1.e-9)
        info=dict(arms=ARMS,clocks=CLOCKS,shifts_m=SHIFTS,status=STATUS,codes=CODES,seed=SEED,
                  draws=DRAWS,opportunities=N,change=CHANGE,pre=PRE,screens=SCREENS,axis=axis.tolist(),
                  assumed_completion_s=.050,window=5,required=2,span=3)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(r)),
                         ('settings',json.dumps(info)),('grid',json.dumps(g))])
        t,age,primary,z,u,kept,offset,noise=randomize()
        extra=np.broadcast_to(.5*(np.arange(N)>=CHANGE),t.shape)
        tags={k:marks(age,extra,z,u,primary,k) for k in CLOCKS}
        epoch=t-age-extra
        match=asof(t,Q,Q+.05,offset,'wait50')
        fixed=('assumed',match.tick,match.observed_s,None)
        records={}
        for k,take in enumerate(grid.execute('SELECT * FROM takes ORDER BY id'),1):
            stop()
            i,_,_,config,_,_,actor,start,_,sha,_,rig,prior_id,_=take
            db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',take)
            if config not in records:
                _,begin,name,point,_=px.reference(config)
                truth=(point(begin+epoch.ravel())@axis).reshape(t.shape)
                records[config]=(begin,name,truth+noise)
            begin,name,report=records[config]
            if (begin,name)!=(start,actor):
                raise ValueError('wrong simulator reference')
            old=list(cues.execute("""SELECT tick,e,north,up,ve,vn,vu FROM epochs
                       WHERE id=? AND method='cap4' ORDER BY tick""",(i,)))
            rows=list(grid.execute("""SELECT tick,e,north,up,ve,vn,vu,old_keep,keep,old_short,short
                             FROM fits WHERE id=? ORDER BY tick""",(i,)))
            if any([r[0] for r in table]!=list(range(len(Q))) for table in (old,rows)):
                raise ValueError('missing optical states')
            prior,current=(np.asarray([r[1:7] for r in table],float).reshape(-1,2,3)@axis
                           for table in (old,rows))
            m0,m1,s0,s1=np.asarray([r[7:] for r in rows],int).T
            schedules=[fixed]
            if rig=='moving':
                schedules.append(measured(src,prior_id,sha,report))
            for delivery,indices,relative,ref in schedules:
                key=i,delivery
                db.execute('INSERT INTO schedules VALUES (?,?,?,?,?)',
                      (*key,pack(indices,'<i2'),pack(relative,'<f8'),pack(report,'<f8')))
                for arm in ARMS:
                    if arm=='legacy':
                        args=prior,m0,s0,'original'
                    else:
                        args=current,m1,s1,arm
                    project_state,mask,short,rule=args
                    status,pos,speed=screen(*project_state.T,indices,kept,mask,short,rule)
                    if arm=='legacy' and ref is not None and not np.array_equal(status,ref):
                        raise ValueError('different original availability')
                    db.execute('INSERT INTO signals VALUES (?,?,?,?)',(*key,arm,pack(status,'u1')))
                    for clock,tag in tags.items():
                        bounds=project(report,pos,speed,relative,primary,tag)
                        result=actions(bounds)
                        if arm=='legacy' and ref is not None:
                            if not np.array_equal(result,original(controls,prior_id,clock)):
                                raise ValueError('confirmation changed')
                        db.execute('INSERT INTO votes VALUES (?,?,?,?,?)',
                                   (*key,arm,clock,pack(result,'i1')))
            if k%10==0:
                print('Checked',k,'of 125 recordings',flush=True)
                db.commit()
    if db.execute('SELECT count(*) FROM votes').fetchone()!=(140*len(ARMS)*len(CLOCKS),):
        raise ValueError('incomplete experiment')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('grid','cues','rolling','controls','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files={k:getattr(a,k) for k in ('grid','cues','rolling','controls')}
    for k in ('screen_study','screen_vote','rolling_study','rolling_evidence','distinct_reports',
              'transition_clock','fit_consistency','path_fallback','receipt_clock','moving_audit',
              'pixel_audit','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    files['flight']=Path(__file__).resolve().parents[1]/'flight.py'
    create(a,'screen_study_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
