"""Check real paced service logs, re-run grouped decisions and apply optical delivery budgets."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from . import projective_delivery as base
from .analysis_export import states
from .frozen_pairs import create
from .moving_audit import px,replay,selected
from .paced_stereo import order
from .queue_deadlines import quality
from .reserve_protocol import digest,identifier
from .stereo_stages import select,RULES

EXTRA="""
CREATE TABLE wall(id INTEGER,slot INTEGER,ready_s REAL,admit_s REAL,a_start_s REAL,a_finish_s REAL,
 b_start_s REAL,b_finish_s REAL,group_start_s REAL,fit_s REAL,registered INTEGER,
 changed_a INTEGER,changed_b INTEGER,PRIMARY KEY(id,slot),
 FOREIGN KEY(id,slot) REFERENCES frames) WITHOUT ROWID;
CREATE TABLE runs(id INTEGER PRIMARY KEY REFERENCES schedules,job INTEGER UNIQUE,
 capacity INTEGER,started_utc TEXT,memory_retries TEXT);
CREATE TABLE optical(id INTEGER REFERENCES schedules,tick INTEGER,t_s REAL,status TEXT,vote TEXT,
 true_e REAL,true_n REAL,true_u REAL,true_ve REAL,true_vn REAL,true_vu REAL,
 e REAL,north REAL,up REAL,ve REAL,vn REAL,vu REAL,along_m REAL,horizontal_m REAL,
 vertical_m REAL,speed_mps REAL,changed INTEGER,PRIMARY KEY(id,tick)) WITHOUT ROWID;
CREATE VIEW measured AS SELECT * FROM timing JOIN wall USING(id,slot) JOIN runs USING(id);
"""


def clock(rows,capacity):
    if capacity not in (1,2):
        raise ValueError('invalid number of pairs')
    finished=[]
    prev=-1
    l=r=0.
    for row in rows:
        s=row['slot']
        times=row['clock']
        ready,admit,a,b,c,d,group,end=times
        fit=row['fit_s']
        if not (prev<s<480 and (prev!=-1 or s==0) and np.isfinite([*times,fit]).all()
                and 0.<=ready<=admit and s/30.-1.e-8<=admit
                and max(admit,l)<=a<=b<=group<=end and max(admit,r)<=c<=d<=group
                and 0.<=fit<=d-c+1.e-8 and (not finished or group>=finished[-1])
                and (len(finished)<capacity or admit>=finished[-capacity])):
            raise ValueError('invalid stage order, work limit or exposure clock')
        prev=s
        l,r=b,d
        finished.append(end)
        yield (s,b-a,d-c,end-group,end-admit,end),(*times[:-1],fit,int(row['available']))


def inputs(a,parent):
    meta={k:json.loads(v) for k,v in parent.execute('SELECT * FROM meta')}
    plan=json.loads((a.campaign/'manifest.json').read_bytes())
    parent.row_factory=sqlite3.Row
    cells=[dict(r) for r in parent.execute("""SELECT * FROM sources JOIN runs USING(sha)
             WHERE mode='similarity' ORDER BY config,sky""")]
    parent.row_factory=None
    modules=('paced_stereo','projective_replay','scale_similarity','center_scale',
             'digital_zoom','moving_replay','live_pair','live_group')
    if (meta['study']!='projective_audit_v1' or plan['study']!='paced_stereo_v1'
        or plan['cv_seeds']!=[449,442] or plan['settings']!=meta['plan']['settings']
        or plan['parent']!=digest(a.source) or len(cells)!=15
        or plan['plan']!=[list(r) for r in order(cells)]
        or plan['code']!={k:digest(Path(__file__).with_name(k+'.py')) for k in modules}):
        raise ValueError('different detector, schedule or campaign')
    return meta,plan


def trial(a,db,parent,i,tag,cell,capacity):
    key=cell['sha']
    src=a.traces/('job%03d'%cell['job'])/'motion.json'
    folder=a.campaign/f'job{i:03}'
    stamp=json.loads((folder/'complete.json').read_bytes())
    trace=folder/'motion.json'
    if (stamp['job']!=i or stamp['plan']!=tag or digest(trace)!=stamp['trace']
            or digest(src)!=cell['trace']):
        raise ValueError('changed trace')
    data=json.loads(trace.read_bytes())
    ref=json.loads(src.read_bytes())
    info=data['summary']
    if (not info['group'] or info['capacity']!=capacity or data['cameras']!=ref['cameras']
            or any(info[k]!=ref['summary'][k] for k in ('mode','profile','sky','shot','edge'))):
        raise ValueError('different camera or recording')
    idx=db.execute('INSERT INTO schedules VALUES (NULL,?,?,?,?,?)',
        (key,'similarity','one' if capacity==1 else 'two',cell['trace'],stamp['trace'])).lastrowid
    db.execute('INSERT INTO runs VALUES (?,?,?,?,?)',(idx,i,capacity,stamp['start_utc'],
                                                  json.dumps(stamp['incomplete_for_memory'])))
    done={}
    changes=[0,0]
    rows=data['samples']
    for r,base_row,(times,wall) in zip(rows,ref['samples'],clock(rows,capacity),strict=True):
        s=r['slot']
        if s!=base_row['slot'] or not r['available'] and r['views'][1]:
            raise ValueError('changed epoch or invalid output')
        diff=[int(x!=y) for x,y in zip(r['views'],base_row['views'],strict=True)]
        for j in (0,1):
            changes[j]+=diff[j]
        done[s]=times[-1]
        db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?)',(idx,*times))
        db.execute('INSERT INTO wall VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',(idx,s,*wall,*diff))
    if changes!=info['changed_views']:
        raise ValueError('inconsistent per-eye differences')
    # Recompute the online tracker and verify all previously recorded predictions and votes.
    group,traces=replay(data)
    fleet,start,actor,point,_=px.reference(cell['config'])
    if actor!=cell['aircraft'] or start!=cell['start_s']:
        raise ValueError('trajectory changed')
    def pos(t):
        return point(start+t)
    optical=selected(group,traces,fleet,start,actor)
    axis=px.pair.basis()[0]
    control=parent.execute("SELECT * FROM states WHERE sha=? AND mode='similarity' ORDER BY tick",(key,))
    for row,old in zip(states(0,optical,pos,axis),control,strict=True):
        if row[1:3]!=old[2:4]:
            raise ValueError('different query epochs')
        changed=int(row[3:5]!=old[4:6] or not np.allclose(np.array(row[5:],float),
                 np.array(old[6:],float),atol=1.e-6,rtol=0.,equal_nan=True))
        if changed and not any(changes):
            raise ValueError('unchanged detections changed a state')
        db.execute('INSERT INTO optical VALUES ('+','.join(['?']*22)+')',(idx,*row[1:],changed))
    for rule in RULES:
        x,src_ticks,why=select(optical,done,rule)
        db.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       ((idx,rule,*r) for r in quality(x,src_ticks,why,done,pos,axis)))
        calls=list(base.evidence(x,actor,pos,axis))
        if rule=='offline' and not any(changes):
            base.check_control(parent,key,'similarity',calls)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       ((idx,rule,*r) for r in calls))


def run(a,db,stop):
    db.executescript(base.DDL+EXTRA)
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as parent:
        meta,plan=inputs(a,parent)
        db.executemany('INSERT INTO meta VALUES (?,?)',[
            ('parent',json.dumps(meta)),('plan',json.dumps(plan)),
            ('budgets',json.dumps(dict(rules=RULES,policy=base.POLICIES,
              units='seconds, metres, metres per second, 100 ms ticks, 30 Hz slots')))])
        db.executemany('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',parent.execute('SELECT * FROM sources'))
        tag=identifier(plan)
        for i,(cell,capacity) in enumerate(plan['plan'],1):
            stop()
            trial(a,db,parent,i,tag,cell,capacity)
            db.commit()
            print('Checked',i,'of 30',flush=True)
    for table,n in [('frames',14338),('wall',14338),('runs',30),('optical',3930),
                     ('queries',3930*len(RULES)),('draws',30*256*len(RULES))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=n:
            raise ValueError('unexpected '+table+' total')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','traces','campaign','output'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    modules=('paced_stereo','paced_stereo_audit','stereo_stages','projective_delivery','live_group',
             'live_group_audit','queue_deadlines','analysis_export','absolute_gap','persistent_trials',
             'moving_audit','age_provenance_trials','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in modules}
    files.update(source=a.source,manifest=a.campaign/'manifest.json',
                 flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'paced_stereo_audit_v1',files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
