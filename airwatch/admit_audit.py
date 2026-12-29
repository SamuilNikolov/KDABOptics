"""Audit dropped stereo inputs and compare measurements on common 10 Hz epochs."""
import argparse
from datetime import datetime
import json
from pathlib import Path

import numpy as np

from . import paced_stereo_audit as audit
from .admit_stereo import admit,manifest
from .analysis_export import states
from .frozen_pairs import create
from .live_delivery import select_motion
from .midday_audit import read
from .moving_audit import px,replay,selected
from .queue_deadlines import quality
from .reserve_protocol import digest,identifier
from .stereo_stages import select,RULES

DDL="""
CREATE TABLE admission(id INTEGER REFERENCES schedules,slot INTEGER,kept INTEGER,reason TEXT,
 PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE acquisition(id INTEGER PRIMARY KEY REFERENCES runs,block INTEGER,rate INTEGER,
 ordinal INTEGER,registration TEXT,n_tracks INTEGER,lock_slot INTEGER,first_slot INTEGER,
 n_matches INTEGER);
"""


def check_schedule(data,ref,rate,weather=False):
    rows=data['samples']
    slots=[r['slot'] for r in ref['samples']]
    if (not slots or slots[0]!=0 or slots[-1]>=480 or slots!=sorted(set(slots)) or
        not weather and len(slots)!=480 or
        [r['slot'] for r in rows]!=[s for s in slots if admit(s,rate)] or
        data['dropped']!=[s for s in slots if not admit(s,rate)]):
        raise ValueError('invalid admission schedule')
    if data['summary']['rate']!=rate or data['summary']['capacity']!=1:
        raise ValueError('wrong admission settings')
    return {r['slot']:r for r in ref['samples']}


def decisions(available,rate):
    for s in range(480):
        reason='no_image' if s not in available else 'kept' if admit(s,rate) else 'rate'
        yield s,int(reason=='kept'),reason


def trial(a,db,source,j,tag,block,cell,rate):
    key=cell['sha']
    src=a.traces/('job%03d'%cell['job'])/'motion.json'
    folder=a.campaign/f'job{j:03}'
    stamp=json.loads((folder/'complete.json').read_bytes())
    trace=folder/'motion.json'
    if (stamp['job']!=j or stamp['plan']!=tag or digest(trace)!=stamp['trace']
            or digest(src)!=cell['trace']):
        raise ValueError('changed trace')
    data=json.loads(trace.read_bytes())
    ref=json.loads(src.read_bytes())
    available=check_schedule(data,ref,rate,a.weather)
    observed=[s for s, in source.execute("""SELECT slot FROM slots WHERE sha=?
              AND mode='similarity' AND reason!='no_image' ORDER BY slot""",(key,))]
    if observed!=list(available):
        raise ValueError('source availability mismatch')
    info=data['summary']
    if (not info['group'] or data['cameras']!=ref['cameras']
            or any(info[k]!=ref['summary'][k] for k in ('mode','profile','sky','shot','edge'))):
        raise ValueError('different camera or recording')
    idx=db.execute('INSERT INTO schedules VALUES (NULL,?,?,?,?,?)',
        (key,'block'+str(block),'hz'+str(rate),cell['trace'],stamp['trace'])).lastrowid
    db.execute('INSERT INTO runs VALUES (?,?,?,?,?)',(idx,j,1,stamp['start_utc'],
                                                  json.dumps(stamp['incomplete_for_memory'])))
    db.executemany('INSERT INTO admission VALUES (?,?,?,?)',
                   ((idx,*row) for row in decisions(available,rate)))
    done={}
    changes=[0,0]
    rows=data['samples']
    for r,(times,wall) in zip(rows,audit.clock(rows,1),strict=True):
        s=r['slot']
        if not r['available'] and r['views'][1]:
            raise ValueError('detection from missing view')
        diff=[int(x!=y) for x,y in zip(r['views'],available[s]['views'],strict=True)]
        for eye in (0,1):
            changes[eye]+=diff[eye]
        done[s]=times[-1]
        db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?)',(idx,*times))
        db.execute('INSERT INTO wall VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',(idx,s,*wall,*diff))
    if changes!=info['changed_views']:
        raise ValueError('different change totals')
    group,traces=replay(data)
    chosen,first=select_motion(traces)
    track=group.tracks.get(chosen)
    lock=None if track is None else track.lock_slot
    matches=0 if track is None else len(track.matches)
    db.execute('INSERT INTO acquisition VALUES (?,?,?,?,?,?,?,?,?)',
               (idx,block,rate,1+(j-1)%(6 if a.weather else 3),'similarity',len(group.tracks),lock,
                None if chosen is None else int(first),matches))
    fleet,start,actor,point,_=px.reference(cell['config'])
    if actor!=cell['aircraft'] or start!=cell['start_s']:
        raise ValueError('trajectory changed')
    def pos(t):
        return point(start+t)
    optical=selected(group,traces,fleet,start,actor)
    axis=px.pair.basis()[0]
    control=source.execute("SELECT * FROM states WHERE sha=? AND mode='similarity' ORDER BY tick",(key,))
    for row,old in zip(states(0,optical,pos,axis),control,strict=True):
        if row[1:3]!=old[2:4]:
            raise ValueError('different query epochs')
        changed=int(row[3:5]!=old[4:6] or not np.allclose(np.array(row[5:],float),
                 np.array(old[6:],float),atol=1.e-6,rtol=0.,equal_nan=True))
        if changed and rate==30 and not any(changes):
            raise ValueError('unexplained state change')
        db.execute('INSERT INTO optical VALUES ('+','.join(['?']*22)+')',(idx,*row[1:],changed))
    for rule in RULES:
        x,src_ticks,why=select(optical,done,rule)
        db.executemany('INSERT INTO queries VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       ((idx,rule,*r) for r in quality(x,src_ticks,why,done,pos,axis)))
        calls=list(audit.base.evidence(x,actor,pos,axis))
        if rule=='offline' and rate==30 and not any(changes):
            audit.base.check_control(source,key,'similarity',calls)
        db.executemany('INSERT INTO draws VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       ((idx,rule,*r) for r in calls))


def run(a,db,stop):
    db.executescript(audit.base.DDL+audit.EXTRA+DDL)
    spec=manifest(a.prior,a.weather)
    tag=identifier(spec)
    if (identifier(json.loads((a.campaign/'manifest.json').read_bytes()))!=tag or
            spec['original']['parent']!=digest(a.source)):
        raise ValueError('different parent or implementation')
    db.executemany('INSERT INTO meta VALUES (?,?)',[('plan',json.dumps(spec)),
                   ('policies',json.dumps(dict(delivery=RULES,limits=audit.base.POLICIES)))])
    with read(a.source) as source:
        sources={cell['sha'] for _,cell,_ in spec['plan']}
        db.executemany('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)',
                       (r for r in source.execute("SELECT * FROM sources") if r[0] in sources))
        for j,args in enumerate(spec['plan'],1):
            stop()
            trial(a,db,source,j,tag,*args)
            db.commit()
            print('Verified',j,'of',len(spec['plan']),flush=True)
    jobs=60 if a.weather else 30
    kept,missing=db.execute("SELECT sum(kept),sum(reason='no_image') FROM admission").fetchone()
    if missing!=(186 if a.weather else 0) or (not a.weather and kept!=12000):
        raise ValueError('wrong number of input images')
    for table,n in [('admission',jobs*480),('frames',kept),('wall',kept),
                    ('optical',jobs*131),('draws',jobs*256*len(RULES)),
                    ('queries',jobs*131*len(RULES))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=n:
            raise ValueError('incomplete '+table)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','prior','traces','campaign','output'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--weather',action='store_true')
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    names=('admit_audit','admit_stereo','midday_audit','repeat_midday','paced_stereo',
           'paced_stereo_audit','projective_delivery','stereo_stages','live_delivery',
           'queue_deadlines','moving_audit','analysis_export','persistent_trials',
           'absolute_gap','live_group_audit','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    files.update(source=a.source,prior=a.prior,manifest=a.campaign/'manifest.json',
                 flight=Path(__file__).resolve().parents[1]/'flight.py')
    study='weather_admission_audit_v1' if a.weather else 'admit_audit_v1'
    create(a,study,files,lambda db,stop:run(a,db,stop))


if __name__=='__main__':
    main()
