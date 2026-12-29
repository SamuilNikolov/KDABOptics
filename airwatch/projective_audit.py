"""Audit blind registrations against the known pinhole maps after re-detection."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from optics import lens_from_record
from . import second_lock
from .analysis_export import metadata,states
from .digital_zoom import magnification
from .frozen_pairs import create
from .live_delivery import select_motion
from .moving_audit import px,replay,selected
from .projective_bound import grids,project
from .projective_replay import MODES,order,projection_change
from .queue_deadlines import compare
from .refresh_audit import AUX,DDL,POLICIES,name,optical_estimate,record
from .reserve_protocol import digest,identifier
from .scale_challenge import errors
from .scale_replay import inputs

EXTRA="""
CREATE TABLE warps(sha TEXT,mode TEXT,slot INTEGER,status TEXT,
 applied TEXT,estimate TEXT,max_px REAL,rms_px REAL,holdout_px REAL,registration_s REAL,
 queue_s REAL,finish_s REAL,PRIMARY KEY(sha,mode,slot),
 FOREIGN KEY(sha,mode,slot) REFERENCES slots) WITHOUT ROWID;
CREATE TABLE selections(sha TEXT,mode TEXT,first_slot INTEGER,track_a INTEGER,track_b INTEGER,
 PRIMARY KEY(sha,mode),FOREIGN KEY(sha,mode) REFERENCES runs) WITHOUT ROWID;
CREATE VIEW exposure AS SELECT * FROM slots JOIN sources USING(sha)
 LEFT JOIN warps USING(sha,mode,slot);
"""


def measure(lens,mode,row,check):
    """Check the injected map, reported error, held-out stencil, service and failure flags."""
    s=row['slot']
    h=projection_change(lens,s)
    actual=np.asarray(row['applied'],float)
    if actual.shape!=(3,3) or not np.allclose(h,actual,atol=1.e-10,rtol=0):
        raise ValueError('different injected transform')
    sec=row['seconds_b']
    reg=row['registration_s']
    if (len(sec)!=3 or not np.isfinite([reg,*sec]).all() or min(sec)<0 or
            not 0<=reg<=sec[0] or sec[0]+sec[1]>sec[2]+1.e-6 or
            (not row['available'] and row['views'][1])):
        raise ValueError('bad timing or inconsistent detections')
    if row['estimate'] is None:
        if (row['status'] in ('ok','reported') or mode=='oracle' or row['available'] or
                row['max_px'] is not None or row['rms_px'] is not None):
            raise ValueError('invalid missing transform')
        return None
    est=np.asarray(row['estimate'],float)
    if (est.shape!=(3,3) or not np.isfinite(est).all() or
            row['status']!=('reported' if mode=='oracle' else 'ok') or
            mode=='oracle' and not np.array_equal(est,actual)):
        raise ValueError('invalid reported transform')
    score=errors(h,est,(lens.w,lens.h))
    if not np.allclose(score,(row['max_px'],row['rms_px']),atol=1.e-7,rtol=0):
        raise ValueError('changed error')
    result=float(np.max(np.linalg.norm(project(h,check)-project(est,check),axis=1)))
    if not np.isfinite(result):
        raise ValueError('nonfinite holdout error')
    return result


def frames(db,key,mode,control,data):
    if data['cameras']!=control['cameras']:
        raise ValueError('different nominal geometry')
    meta=dict(edge=data['summary']['edge'],cameras=data['cameras'])
    lens=lens_from_record(meta,1,True)
    check=grids(lens)[1]
    previous=-1
    finish=0.
    seen=set()
    for old,r in zip(control['samples'],data['samples'],strict=True):
        s=r['slot']
        if (s!=old['slot'] or not previous<s<480 or r['views'][0]!=old['views'][0]):
            raise ValueError('different schedule or first camera detections')
        previous=s
        seen.add(s)
        worst=measure(lens,mode,r,check)
        sec=r['seconds_b']
        start=max(finish,s/30.)
        finish=start+sec[2]
        status='ready' if r['available'] else ('crop' if worst is not None else 'unregistered')
        db.execute('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
                   (key,mode,s,magnification(s),int(r['available']),status,*sec))
        db.execute('INSERT INTO warps VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                   (key,mode,s,r['status'],json.dumps(r['applied']),
                    None if worst is None else json.dumps(r['estimate']),
                    r['max_px'],r['rms_px'],worst,r['registration_s'],start-s/30.,finish))
    if 0 not in seen:
        raise ValueError('missing initial calibration')
    db.executemany('INSERT INTO slots VALUES (?,?,?,?,?,?,?,?,?)',
                   ((key,mode,s,magnification(s),0,'no_image',None,None,None)
                    for s in sorted(set(range(480))-seen)))


def score(db,key,mode,data,cell):
    # Strip the injected transform, registration scores and timings before association.
    clean=dict(summary=data['summary'],cameras=data['cameras'],
               samples=[dict(slot=r['slot'],views=r['views']) for r in data['samples']])
    group,traces=replay(clean)
    initial,first=select_motion(traces)
    db.execute('INSERT INTO selections VALUES (?,?,?,?,?)',
               (key,mode,first,*(initial if initial is not None else (None,None))))
    if initial is not None:
        db.executemany('INSERT INTO pairs VALUES ('+','.join(['?']*15)+')',
            ((key,mode,s,*initial,a['model'],b['model'],a['width_px'],b['width_px'],
              a['height_px'],b['height_px'],*a['anchor_px'],*b['anchor_px'])
             for s,a,b in group.tracks[initial].matches if s>=first))
    samples=clean['samples']
    proposals,polls=second_lock.windows(group,traces,samples)
    db.executemany('INSERT INTO polls VALUES ('+','.join(['?']*13)+')',
                   ((key,mode,*row) for row in polls))
    streams={p:second_lock.follow(group,traces,samples,proposals,p) for p in POLICIES[1:]}
    # Only the scorer can see the designated actor, full trajectory or timing draws.
    fleet,start,actor,point,_=px.reference(cell['config'])
    if actor!=cell['aircraft'] or start!=cell['start_s']:
        raise ValueError('changed truth reference')
    def pos(t):
        return point(start+t)
    axis=px.pair.basis()[0]
    for p in POLICIES:
        arm=name(mode,p)
        if p=='locked':
            opt=selected(group,traces,fleet,start,actor)
        else:
            tracks,answers,actions=streams[p]
            db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)',
                           ((key,arm,*row) for row in actions))
            opt=optical_estimate(group.lenses,tracks,answers,fleet,start,actor)
        db.executemany('INSERT INTO states VALUES ('+','.join(['?']*22)+')',
                       ((key,arm,*r[1:]) for r in states(0,opt,pos,axis)))
        trials=list(compare(opt,actor,pos,axis))
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?)',
                       ((key,arm,*r) for r in trials))
        if any(r[5]=='unsupported' for r in trials):
            raw=opt[0],np.zeros_like(opt[1]),opt[2]
            for r,v in zip(trials,compare(raw,actor,pos,axis),strict=True):
                if r[5]=='unsupported':
                    if v[3] is None or r[:3]!=v[:3]:
                        raise ValueError('missing unfiltered interval')
                    db.execute('INSERT INTO outside_support VALUES (?,?,?,?,?,?,?,?)',(key,arm,v[0],*v[3:]))


def verify_plan(a):
    plan=json.loads((a.campaign/'manifest.json').read_bytes())
    settings,cells=inputs(a.parent)
    expected=('scale_replay','digital_zoom','scale_similarity','center_scale',
              'projective_replay','scale_challenge')
    if (plan['study']!='projective_replay_v1' or plan['parent']!=digest(a.parent)
            or plan['cv_seed']!=442 or plan['settings']!=settings or
            plan['plan']!=[list(r) for r in order(cells)] or
            plan['code']!={k:digest(Path(__file__).with_name(k+'.py')) for k in expected}):
        raise ValueError('changed reference, model or controller')
    return plan


def run(a,db,stop):
    db.executescript(DDL+AUX+EXTRA)
    plan=verify_plan(a)
    tag=identifier(plan)
    with closing(sqlite3.connect(a.parent.resolve().as_uri()+'?mode=ro',uri=True)) as parent:
        meta={k:json.loads(v) for k,v in parent.execute('SELECT * FROM meta')}
        db.executemany('INSERT INTO meta VALUES (?,?)',(
          ('parent',json.dumps(meta)),('plan',json.dumps(plan)),
          ('timing',json.dumps(metadata(px.pair.basis()[0])))))
        db.executemany('INSERT INTO methods VALUES (?,?,?)',
                       ((name(m,p),m,p) for m in ('trim',*MODES) for p in POLICIES))
        for i,(cell,mode) in enumerate(plan['plan'],1):
            stop()
            key=cell['sha']
            if i%3==1:
                source=parent.execute('SELECT * FROM sources WHERE sha=?',(key,)).fetchone()
                db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',source)
                fixed=a.fixed/('job%03d'%cell['job'])/'motion.json'
                ref=json.loads(fixed.read_bytes())
                # Recompute controls including every original 1 Hz interval.
                record(db,parent,fixed,cell,'trim',ref,cell['job'],cell['trace'])
            folder=a.campaign/f'job{i:03}'
            stamp=json.loads((folder/'complete.json').read_bytes())
            trace=folder/'motion.json'
            if stamp['job']!=i or stamp['plan']!=tag or digest(trace)!=stamp['trace']:
                raise ValueError('different plan or detector trace')
            data=json.loads(trace.read_bytes())
            m=data['summary']
            if (m['mode'],m['shot'],m['sky'],m['profile'])!=(mode,cell['config'],cell['sky'],'Guarded 811'):
                raise ValueError('different scheduled method or recording')
            db.executemany('INSERT INTO runs VALUES (?,?,?,?)',
                           ((key,name(mode,p),stamp['trace'],i) for p in POLICIES))
            frames(db,key,mode,ref,data)
            score(db,key,mode,data,cell)
            if i%3==0:
                db.commit()
                print('Checked',i,'of',len(plan['plan']),flush=True)
    for table,n in [('sources',15),('runs',180),('states',23580),('draws',46080),
                    ('slots',28800),('selections',45),('warps',21507)]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()!=(n,):
            raise ValueError('incomplete schedule in '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','fixed','campaign','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    files={k:Path(__file__).with_name(k+'.py') for k in (
        'projective_replay','projective_audit','projective_bound','scale_replay','digital_zoom',
        'scale_similarity','center_scale','scale_challenge','refresh_audit','zoom_audit','second_lock',
        'live_pair','live_group','live_group_audit','stereo_stream','live_delivery','queue_deadlines',
        'moving_audit','pixel_audit','analysis_export','persistent_trials','absolute_gap','frozen_pairs')}
    files.update(parent=a.parent,plan=a.campaign/'manifest.json')
    for k in ('flight','optics'):
        files[k]=Path(__file__).resolve().parents[1]/(k+'.py')
    create(a,'projective_audit_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
