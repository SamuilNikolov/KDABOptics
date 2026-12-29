"""Cross-recording selection on the two archived real-video service-time replays."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from .anchor_comparison import write
from .clip_choice import COSTS,FLOORS,Review,choose,evaluate,transitions
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .peak_cadence import POLICIES
from .peak_track import MODES
from .peak_worker_report import PERIOD_MS

DDL="""
CREATE TABLE reviews(source TEXT,workers INTEGER,policy TEXT,mode TEXT,block INTEGER,
 frame INTEGER,delivery TEXT,result TEXT,score REAL,
 PRIMARY KEY(source,workers,policy,mode,block,frame)) WITHOUT ROWID;
CREATE TABLE grid(source TEXT,workers INTEGER,policy TEXT,mode TEXT,floor REAL,counts TEXT,
 PRIMARY KEY(source,workers,policy,mode,floor)) WITHOUT ROWID;
CREATE TABLE trials(target TEXT,workers INTEGER,selection TEXT,cost INTEGER,donor TEXT,
 policy TEXT,mode TEXT,floor REAL,events TEXT,
 PRIMARY KEY(target,workers,selection,cost)) WITHOUT ROWID;
"""
LABELS=('correct','wrong','unconfirmed','screened','late','skipped','uncertain_issued','uncertain_other')
OPTIONS=tuple((p,m) for p in POLICIES for m in MODES)
FIXED={'winner':('fifo','winner',0.),'confirm':('fifo','winner_confirm',0.)}


def load(db,src,workers,peaks,name,w):
    changed={(b,i,r):v for b,i,r,v in workers.execute("""SELECT block,frame,rank,score FROM changes
                     WHERE source=? AND workers=?""",(name,w))}
    base={(i,r):v for i,r,v in peaks.execute(
        'SELECT frame,rank,score FROM candidates WHERE source=?',(name,))}
    results={k:[] for k in OPTIONS}
    for p,m,b,i,t,y,r in src.execute("""SELECT policy,mode,block,frame,delivery,result,rank
            FROM decisions JOIN events USING(source,block,workers,policy,frame)
            WHERE source=? AND workers=? AND result!='not_reviewed' ORDER BY block,frame""",(name,w)):
        value=None
        if r is not None:
            if (b,i,r) in changed:
                value=changed[b,i,r]
            else:
                # The worker archive records every score change greater than 1e-5.
                value=base[i,r]
                if min(abs(value-x) for x in FLOORS)<=1.e-5:
                    raise ValueError('threshold decision ambiguous at archived precision')
        results[p,m].append(Review(b,i,t,y,value))
        db.execute('INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?,?)',(name,w,p,m,b,i,t,y,value))
    panel={}
    for arm,counts,events in evaluate(results,OPTIONS):
        if sum(counts[k] for k in LABELS[:6])!=6*19:
            raise ValueError('wrong reviewed count')
        panel[arm]=(counts,events)
        db.execute('INSERT INTO grid VALUES (?,?,?,?,?,?)',(name,w,*arm,json.dumps(counts)))
    first=results[OPTIONS[0]]
    if (sorted({r.block for r in first})!=list(range(6))
            or any([(r.frame,r.result=='uncertain') for r in first if r.block==b]!=
                   [(r.frame,r.result=='uncertain') for r in first if r.block==0] for b in range(1,6))):
        raise ValueError('incomplete repeat blocks')
    return panel


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.cadence) as src,read(a.workers) as workers,read(a.peaks) as peaks:
        prior={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (prior['study']!='peak_cadence_v1' or prior['settings']['budgets']!=PERIOD_MS or
                any(prior['hashes'][k]!=own[k] for k in
                    ('workers','peaks','peak_cadence','peak_track','peak_worker_report','cadence_study'))
                or prior['parent']['hashes']['peak_workers']!=own['peak_workers']):
            raise ValueError('mismatched timing and rank sources')
        settings=dict(floors=FLOORS,costs=COSTS,options=OPTIONS,controls=FIXED,labels=LABELS)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        for w in (1,2,3):
            stop()
            panels={name:load(db,src,workers,peaks,name,w) for name in PERIOD_MS}
            for name,panel in panels.items():
                donor,=set(panels)-{name}
                reference=panel[FIXED['confirm']][1]
                for label in ('winner','confirm','tracker','threshold'):
                    for cost in COSTS if label not in FIXED else (-1,):
                        if label in FIXED:
                            key=FIXED[label]
                        else:
                            train={k:value[0] for k,value in panels[donor].items()
                                   if label=='threshold' or k[-1]==0.}
                            key=choose(train,cost)
                        counts,events=panel[key]
                        source=donor if cost>=0 else ''
                        db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?)',
                                   (name,w,label,cost,source,*key,json.dumps(events)))
                        rows.append(dict(target=name,workers=w,selection=label,penalty=cost,donor=source,
                            policy=key[0],mode=key[1],floor=key[2],reviews=19,repeats=6,
                            **{k:counts[k] for k in LABELS},**transitions(reference,events)))
            db.commit()
    if db.execute('SELECT count(*) FROM trials').fetchone()!=(6*(2+2*len(COSTS)),):
        raise ValueError('incomplete transfer trials')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('cadence','workers','peaks','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(cadence=a.cadence,workers=a.workers,peaks=a.peaks)
    for k in ('clip_choice','clip_choice_study','peak_cadence','peak_workers','peak_worker_report',
              'peak_track','cadence_study','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    rows=[]
    create(a,'clip_choice_v1',files,lambda db,stop:run(a,db,stop,rows))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
