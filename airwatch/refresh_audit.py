"""Audit zoom rectification and single-eye relocking on matched detector traces."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from contextlib import closing

import numpy as np

from . import second_lock
from .analysis_export import states,metadata
from .digital_zoom import magnification
from .frozen_pairs import create
from .live_delivery import select_motion
from .moving_audit import Q,px,replay,selected
from .queue_deadlines import compare
from .reserve_protocol import digest,identifier
from .scale_replay import inputs
from .zoom_audit import DDL

RAW=('trim','reported','blind','stale','center')
POLICIES=('locked','replace','guard')
AUX="""
CREATE TABLE calibration(sha TEXT REFERENCES sources,slot INTEGER,status TEXT,scale REAL,
 tiles INTEGER,consistent INTEGER,score REAL,registration_s REAL,
 PRIMARY KEY(sha,slot)) WITHOUT ROWID;
CREATE TABLE polls(sha TEXT,mode TEXT,slot INTEGER,available_pairs INTEGER,both_detected INTEGER,
 first_present INTEGER,second_present INTEGER,locked_matches INTEGER,possible_matches INTEGER,
 initial_id INTEGER,candidate_id INTEGER,votes INTEGER,reason TEXT,
 PRIMARY KEY(sha,mode,slot),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE decisions(sha TEXT,mode TEXT,slot INTEGER,old_id INTEGER,new_id INTEGER,
 last_match INTEGER,last_fit INTEGER,reason TEXT,
 PRIMARY KEY(sha,mode,slot),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE pairs(sha TEXT,mode TEXT,slot INTEGER,track_a INTEGER,track_b INTEGER,
 vote_a TEXT,vote_b TEXT,width_a REAL,width_b REAL,height_a REAL,height_b REAL,
 ax REAL,ay REAL,bx REAL,by REAL,PRIMARY KEY(sha,mode,slot),
 FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE methods(mode TEXT PRIMARY KEY,registration TEXT,policy TEXT);
CREATE TABLE outside_support(sha TEXT,mode TEXT,draw INTEGER,low_m REAL,high_m REAL,
 control TEXT,minus40 TEXT,plus40 TEXT,PRIMARY KEY(sha,mode,draw),
 FOREIGN KEY(sha,mode,draw) REFERENCES draws) WITHOUT ROWID;
CREATE VIEW emitted AS SELECT d.sha,d.mode,d.draw,d.early,d.late,d.control AS support_code,
 coalesce(d.low_m,x.low_m) AS low_m,coalesce(d.high_m,x.high_m) AS high_m,
 coalesce(x.control,d.control) AS control,coalesce(x.minus40,d.minus40) AS minus40,
 coalesce(x.plus40,d.plus40) AS plus40 FROM draws d LEFT JOIN outside_support x USING(sha,mode,draw);
"""


def name(mode,policy):
    return mode if policy=='locked' else mode+'_'+policy


def optical_estimate(lenses,tracks,answers,fleet,start,actor):
    """Use truth only after the policy has frozen its complete optical output."""
    lookup=[]
    for track in tracks:
        def close(i):
            obs=[(r[0]/30.,r[1+i]) for r in track.matches]
            return px.proximity((lenses[i],obs,{}),fleet,start,actor)
        seen=np.array([r[0] for r in track.matches])
        lookup.append((seen,close(0)&close(1)))
    x=np.full((len(Q),2,3),np.nan)
    bad=np.zeros(len(Q),bool)
    labels=np.full(len(Q),None,object)
    for i,t in enumerate(Q):
        s=round(30*t)
        if s not in answers:
            continue
        idx,pred,labels[i]=answers[s]
        if pred is None:
            continue
        slots,flags=lookup[idx]
        keep=(s-60<=slots)&(slots<=s)
        x[i]=pred
        bad[i]=not keep.any() or not flags[keep].all()
    return x,bad,labels


def check_control(parent,key,mode,points,draws):
    old=parent.execute('SELECT * FROM states WHERE sha=? AND mode=? ORDER BY tick',(key,mode))
    for r,v in zip(points,old,strict=True):
        if r[:6]!=v[:6]:
            raise ValueError('changed baseline vote or support')
        np.testing.assert_allclose(np.asarray(r[6:],float),np.asarray(v[6:],float),
                                   rtol=0,atol=1e-6,equal_nan=True)
    old=parent.execute('SELECT * FROM draws WHERE sha=? AND mode=? ORDER BY draw',(key,mode))
    for r,v in zip(draws,old,strict=True):
        if r[:5]!=v[:5] or r[7:]!=v[7:]:
            raise ValueError('changed baseline history')
        np.testing.assert_allclose(np.asarray(r[5:7],float),np.asarray(v[5:7],float),
                                   rtol=0,atol=1e-6,equal_nan=True)


def insert_frames(db,key,control,data):
    if control['cameras']!=data['cameras']:
        raise ValueError('nominal geometry changed')
    seen=set()
    for old,r in zip(control['samples'],data['samples'],strict=True):
        s=r['slot']
        fit=r['fit']
        scale=fit['scale']
        sec=r['seconds_b']
        reg=r['registration_s']
        if (s!=old['slot'] or s in seen or r['views'][0]!=old['views'][0]
                or r['zoom']!=magnification(s) or (scale is None)!=(fit['status']!='ok')
                or scale is not None and not .85<scale<1.335
                or not 0<=fit['consistent']<=fit['tiles']<=48
                or not np.isfinite([reg,*sec]).all() or len(sec)!=3 or min(sec)<0.
                or not 0.<=reg<=sec[0] or sum(sec[:2])>sec[-1]+1.e-6
                or not r['available'] and r['views'][1] or r['available'] and scale is None):
            raise ValueError('unpaired frames or invalid registration')
        seen.add(s)
        reason='ready' if r['available'] else 'unregistered'
        db.execute('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
            (key,'center',s,r['zoom'],int(r['available']),reason,*sec))
        db.execute('INSERT INTO calibration VALUES (?,?,?,?,?,?,?,?)',
            (key,s,fit['status'],scale,fit['tiles'],fit['consistent'],fit['score'],reg))
    for s in sorted(set(range(480))-seen):
        db.execute('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
                   (key,'center',s,magnification(s),0,'no_image',None,None,None))


def record(db,parent,base,cell,mode,control,job,trace):
    key=cell['sha']
    if digest(base)!=trace:
        raise ValueError('unexpected trace')
    data=json.loads(base.read_bytes())
    m=data['summary']
    if (m['mode'],m['shot'],m['sky'],m['profile'])!=(mode,cell['config'],cell['sky'],'Guarded 811'):
        raise ValueError('different recording or detector')
    for policy in POLICIES:
        db.execute('INSERT INTO runs VALUES (?,?,?,?)',(key,name(mode,policy),trace,job))
    if mode=='center':
        insert_frames(db,key,control,data)
    else:
        db.executemany('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
          parent.execute('SELECT * FROM slots WHERE sha=? AND mode=?',(key,mode)))
    group,traces=replay(data)
    initial,first=select_motion(traces)
    if initial is not None:
        def raw_pairs():
            for s,a,b in group.tracks[initial].matches:
                if s>=first:
                    yield (key,mode,s,*initial,a['model'],b['model'],a['width_px'],b['width_px'],
                           a['height_px'],b['height_px'],*a['anchor_px'],*b['anchor_px'])
        db.executemany('INSERT INTO pairs VALUES ('+','.join(['?']*15)+')',raw_pairs())
    samples=data['samples']
    proposals,polls=second_lock.windows(group,traces,samples)
    db.executemany('INSERT INTO polls VALUES ('+','.join(['?']*13)+')',
                   ((key,mode,*row) for row in polls))
    outputs={policy:second_lock.follow(group,traces,samples,proposals,policy)
             for policy in POLICIES[1:]}
    fleet,start,actor,point,_=px.reference(cell['config'])
    if actor!=cell['aircraft'] or start!=cell['start_s']:
        raise ValueError('different trajectory')
    def pos(t):
        return point(start+t)
    axis=px.pair.basis()[0]
    for policy in POLICIES:
        arm=name(mode,policy)
        if policy=='locked':
            opt=selected(group,traces,fleet,start,actor)
        else:
            tracks,answers,log=outputs[policy]
            db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)',
                           ((key,arm,*row) for row in log))
            opt=optical_estimate(group.lenses,tracks,answers,fleet,start,actor)
        points=[(key,arm,*r[1:]) for r in states(0,opt,pos,axis)]
        radio=[(key,arm,*r) for r in compare(opt,actor,pos,axis)]
        if len(points)!=131 or len(radio)!=256:
            raise ValueError('incomplete schedule')
        if policy=='locked' and mode!='center':
            check_control(parent,key,mode,points,radio)
        db.executemany('INSERT INTO states VALUES ('+','.join(['?']*22)+')',points)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',radio)
        # Keep every comparison the live evidence would allow, even on a bad association.
        if any(r[7]=='unsupported' for r in radio):
            uncensored=(opt[0],np.zeros_like(opt[1]),opt[2])
            for r,v in zip(radio,compare(uncensored,actor,pos,axis),strict=True):
                if r[7]=='unsupported':
                    if v[3] is None:
                        raise ValueError('missing raw interval')
                    db.execute('INSERT INTO outside_support VALUES (?,?,?,?,?,?,?,?)',(key,arm,v[0],*v[3:]))


def run(a,db,stop):
    db.executescript(DDL+AUX)
    parent=sqlite3.connect(a.parent.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in parent.execute('SELECT * FROM meta')}
        settings,cells=inputs(a.parent)
        plan=None if a.archived_only else json.loads((a.center/'manifest.json').read_bytes())
        if plan is not None and (plan['study']!='centered_scale_v1' or plan['parent']!=digest(a.parent)
                or cells!=plan['plan'] or settings!=plan['settings']
                or set(plan['code'])!={'digital_zoom','scale_replay','center_scale'}
                or any(digest(Path(__file__).with_name(k+'.py'))!=v for k,v in plan['code'].items())):
            raise ValueError('changed inputs or implementation')
        db.executemany('INSERT INTO meta VALUES (?,?)',
                       [('parent',json.dumps(meta)),('plan',json.dumps(plan))])
        db.execute('INSERT INTO meta VALUES (?,?)',('timing',json.dumps(metadata(px.pair.basis()[0]))))
        modes=RAW[:-1] if a.archived_only else RAW
        db.executemany('INSERT INTO methods VALUES (?,?,?)',
                       ((name(m,p),m,p) for m in modes for p in POLICIES))
        if a.extend:
            with closing(sqlite3.connect(a.extend.resolve().as_uri()+'?mode=ro',uri=True)) as frozen:
                prior={k:json.loads(v) for k,v in frozen.execute('SELECT * FROM meta')}
                hashes=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
                if (prior['study']!='refresh_archive_v1' or prior['parent']!=meta or
                        prior['hashes']!={k:v for k,v in hashes.items() if k not in ('archive','manifest')}):
                    raise ValueError('incompatible archived run')
                for table in ('sources','runs','slots','states','draws','outside_support','pairs','polls','decisions'):
                    stop()
                    records=frozen.execute('SELECT * FROM '+table)
                    cols=','.join(['?']*len(records.description))
                    db.executemany('INSERT INTO '+table+' VALUES ('+cols+')',records)
                db.commit()
        tag=identifier(plan)
        for j,cell in enumerate(cells,1):
            key=cell['sha']
            if not a.extend:
                db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',
                           parent.execute('SELECT * FROM sources WHERE sha=?',(key,)).fetchone())
            ref=a.fixed/('job%03d'%cell['job'])/'motion.json'
            if digest(ref)!=cell['trace']:
                raise ValueError('different reference trace')
            control=json.loads(ref.read_bytes())
            for mode in (('center',) if a.extend else modes):
                stop()
                if mode=='center':
                    job=j
                    folder=a.center/f'job{j:03}'
                    info=json.loads((folder/'complete.json').read_bytes())
                    if info['job']!=job or info['plan']!=tag:
                        raise ValueError('different registration run')
                    trace=info['trace']
                else:
                    job,trace=parent.execute('SELECT job,trace FROM runs WHERE sha=? AND mode=?',
                                             (key,mode)).fetchone()
                    folder=(a.fixed if mode=='trim' else a.zoom)/f'job{job:03}'
                record(db,parent,folder/'motion.json',cell,mode,control,job,trace)
            db.commit()
            print('Verified',j,'of',len(cells),flush=True)
        for table,n in [('states',5895),('draws',11520),('slots',7200),('runs',45)]:
            if db.execute('SELECT count(*) FROM '+table).fetchone()!=(n*len(modes),):
                raise ValueError('missing data in '+table)
    finally:
        parent.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('parent','fixed','zoom','center','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    variants=p.add_mutually_exclusive_group()
    variants.add_argument('--archived-only',action='store_true')
    variants.add_argument('--extend',type=Path)
    a=p.parse_args()
    files=dict(parent=a.parent)
    if not a.archived_only:
        files['manifest']=a.center/'manifest.json'
    if a.extend:
        files['archive']=a.extend
    for code in ('refresh_audit','scale_replay','center_scale','second_lock','stereo_stream',
                 'live_pair','live_group','live_group_audit','live_delivery','moving_audit',
                 'pixel_audit','analysis_export','queue_deadlines','persistent_trials',
                 'absolute_gap','zoom_audit','digital_zoom','wing_trials','frozen_pairs'):
        files[code]=Path(__file__).with_name(code+'.py')
    for key in ('flight','optics'):
        files[key]=Path(__file__).resolve().parents[1]/(key+'.py')
    study='refresh_archive_v1' if a.archived_only else 'refresh_audit_v1'
    create(a,study,files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
