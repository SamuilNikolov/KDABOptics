"""Replay 30 Hz frozen stereo pairs through alternative image reference points."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from optics import lens_from_record
from . import anchor_offsets as model
from .analysis_export import optional
from .frozen_pairs import create
from .moving_audit import px,Q
from .queue_deadlines import baseline,check_baseline,compare
from .stereo_stream import causal

DDL="""
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,UNIQUE(cohort,take_id));
CREATE TABLE folds(profile TEXT,seed TEXT,eye INTEGER,n_seeds INTEGER,passages INTEGER,
 recordings INTEGER,pairs INTEGER,calibration TEXT,PRIMARY KEY(profile,seed,eye)) WITHOUT ROWID;
CREATE TABLE rays(id INTEGER REFERENCES takes,method TEXT,slot INTEGER,valid INTEGER,
 gap_m REAL,ax REAL,ay REAL,bx REAL,by_ REAL,ax_error REAL,ay_error REAL,bx_error REAL,by_error REAL,
 PRIMARY KEY(id,method,slot)) WITHOUT ROWID;
CREATE TABLE epochs(id INTEGER REFERENCES takes,method TEXT,tick INTEGER,t_s REAL,status TEXT,n INTEGER,
 e REAL,north REAL,up REAL,ve REAL,vn REAL,vu REAL,along_m REAL,vertical_m REAL,speed_mps REAL,
 PRIMARY KEY(id,method,tick)) WITHOUT ROWID;
CREATE TABLE draws(id INTEGER REFERENCES takes,method TEXT,draw INTEGER,early INTEGER,late INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(id,method,draw)) WITHOUT ROWID;
CREATE VIEW optical AS SELECT * FROM epochs JOIN takes USING(id);
CREATE VIEW radio AS SELECT * FROM draws JOIN takes USING(id);
"""


def inputs(db,take,eye):
    lens=lens_from_record(json.loads(take['lens']),eye,True)
    data=np.asarray(db.execute("""SELECT slot,ax,ay,cx,cy,width,height,u,v,visible,nearby
          FROM annotations WHERE id=? AND eye=? ORDER BY slot""",(take['id'],eye)).fetchall(),float)
    if not len(data):
        data=data.reshape(0,11)
    return lens,data[:,0].astype(int),data[:,1:7],data[:,7:9],data[:,9:].all(1)


def fit(archive,out,takes,stop):
    models={}
    for eye in (0,1):
        batches=defaultdict(list)
        for take in takes:
            stop()
            lens,_,p,target,use=inputs(archive,take,eye)
            if use.any():
                x=model.features(p[use],lens)
                y=(target[use]-p[use,:2])/p[use,4:]
                batches[take['profile']].append((take['seed'],take['start_s'],x,y))
        for profile,seed in sorted({(r['profile'],r['seed']) for r in takes}):
            estimator,info=model.train(batches[profile],seed)
            if info[0]!=4:
                raise ValueError('wrong training split')
            models[profile,seed,eye]=estimator
            out.execute('INSERT INTO folds VALUES (?,?,?,?,?,?,?,?)',
                        (profile,seed,eye,*info,json.dumps(estimator.export())))
    return models


def solve(side,rule,models):
    a,b=side
    if not np.array_equal(a[1],b[1]):
        raise ValueError('unpaired rays')
    coords=[]
    rays=[]
    for (lens,slots,pixels,projected,good),estimator in zip(side,models,strict=True):
        # The projected treatment is a diagnostic ceiling, never an estimator input.
        xy=projected if rule=='projected' else estimator.predict(pixels,lens,rule)
        coords.append(xy)
        rays.append(lens.rays(xy))
    result=px.pair.intersect(a[0].eye,rays[0][0],b[0].eye,rays[1][0])
    ok=result.valid&rays[0][1]&rays[1][1]
    save=np.column_stack((coords[0],coords[1],coords[0]-a[3],coords[1]-b[3]))
    return result.midpoint,ok,result.separation,save


def smooth(slots,points,valid,available,first):
    """Use the original acquisition slot and causal window. Input is limited to matched pairs."""
    if (len(slots)!=len(points) or len(slots)!=len(valid) or np.any(np.diff(slots)<=0)
            or not np.isfinite(points[valid]).all()):
        raise ValueError('invalid 3D track')
    x=np.full((len(Q),2,3),np.nan)
    states=[]
    for tick,t in enumerate(Q):
        s=round(t*30)
        use=valid&(slots<=s)&(slots>=s-60)
        n=int(use.sum())
        if first is None:
            status='no_track'
        elif s<first:
            status='before_lock'
        elif s not in available:
            status='no_image'
        elif n<24:
            status='sparse'
        else:
            pred=causal(slots[use]/30.,points[use],s/30.)
            if pred is None:
                status='fit_rejected'
            else:
                x[tick]=pred
                status='supported'
        states.append((status,n))
    return x,states


def evaluate(db,archive,source,take,models):
    idx=take['id']
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               tuple(take[k] for k in ('id','cohort','take_id','config','sky','profile',
                                       'aircraft','start_s','seed','source','first_slot')))
    lenses=[inputs(archive,take,eye) for eye in (0,1)]
    slots=lenses[0][1]
    supported=lenses[0][-1]&lenses[1][-1]
    available={s for s, in archive.execute("SELECT slot FROM slots WHERE id=? AND status!='no_image'",(idx,))}
    fixed=baseline(source,take['take_id'])
    estimators=[models[take['profile'],take['seed'],i] for i in (0,1)]
    _,start,actor,point,truth=px.reference(take['config'])
    if start!=take['start_s'] or actor!=take['aircraft']:
        raise ValueError('different truth')
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    for method in model.METHODS:
        if len(slots):
            points,ok,gap,xy=solve(lenses,method,estimators)
            db.executemany('INSERT INTO rays VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                ((idx,method,int(s),int(v),float(d),*map(float,p))
                 for s,v,d,p in zip(slots,ok,gap,xy,strict=True)))
        else:
            points=np.empty((0,3))
            ok=np.zeros(0,bool)
        x,status=smooth(slots,points,ok,available,take['first_slot'])
        bad=np.zeros(len(Q),bool)
        rows=[]
        for tick,((reason,count),t) in enumerate(zip(status,Q,strict=True)):
            if reason=='supported':
                s=round(t*30)
                bad[tick]=not supported[ok&(slots>=s-60)&(slots<=s)].all()
                if bad[tick]:
                    reason='unsupported'
            p,v=x[tick]
            delta=p-truth[0][tick]
            metrics=(delta@axis,delta[2],(v-truth[1][tick])@axis)
            rows.append((idx,method,tick,float(t),reason,count,*map(optional,(*p,*v,*metrics))))
        db.executemany('INSERT INTO epochs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
        draws=list(compare((x,bad,None),actor,pos,axis))
        if method=='anchor':
            np.testing.assert_allclose(x,fixed[0],atol=1.e-6,rtol=0,equal_nan=True)
            if not np.array_equal(bad,fixed[1]):
                raise ValueError('changed support')
            check_baseline(source,take['take_id'],draws)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',
                       ((idx,method,*r) for r in draws))

def experiment(a,db,stop):
    db.executescript(DDL)
    archive=sqlite3.connect(a.pairs.resolve().as_uri()+'?mode=ro',uri=True)
    archive.row_factory=sqlite3.Row
    try:
        info={k:json.loads(v) for k,v in archive.execute('SELECT * FROM meta')}
        hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (info['study']!='frozen_pairs_v1' or
                any(info['hashes'][k]!=hashes[k] for k in ('original','new','optics','flight','stereo_stream','pair_motion'))):
            raise ValueError('changed observations or geometry')
        db.execute("INSERT INTO meta VALUES ('archive',?)",(json.dumps(info),))
        db.execute("INSERT INTO meta VALUES ('options',?)",(json.dumps(dict(methods=model.METHODS,
                   ridge=model.LAMBDA,cap=model.CAP,units='seconds pixels meters and meters/second')),))
        takes=list(archive.execute('SELECT * FROM takes ORDER BY id'))
        models=fit(archive,db,takes,stop)
        done=0
        for cohort,file in [('original',a.original),('new',a.new)]:
            source=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
            try:
                for take in takes:
                    if take['cohort']!=cohort:
                        continue
                    stop()
                    evaluate(db,archive,source,take,models)
                    done+=1
                    if done%10==0:
                        db.commit()
                        print('Matched',done,'recordings',flush=True)
            finally:
                source.close()
    finally:
        archive.close()
    if (done!=110 or db.execute('SELECT count(*) FROM epochs').fetchone()[0]!=done*131*len(model.METHODS)
            or db.execute('SELECT count(*) FROM draws').fetchone()[0]!=done*256*len(model.METHODS)):
        raise ValueError('incomplete study')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('pairs','original','new','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    files=dict(pairs=a.pairs,original=a.original,new=a.new,code=Path(__file__))
    for key in ('anchor_offsets','frozen_pairs','stereo_stream','pair_motion','queue_deadlines',
                'absolute_gap','persistent_trials','moving_audit','pixel_audit'):
        files[key]=Path(__file__).with_name(key+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    create(a,'anchor_study_v1',files,lambda db,stop:experiment(a,db,stop))


if __name__=='__main__':
    main()
