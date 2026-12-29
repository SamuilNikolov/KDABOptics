"""Transfer strictly trailing confidence screens across two real recordings."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path

from .anchor_comparison import write
from .clip_choice import COSTS,FLOORS,choose,transitions
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .relative_peak import history,screen

LEVELS=(None,*(k/100 for k in range(-16,17,2)),1.)
SPANS={'absolute':None,'short':.5,'recent':1.,'long':2.}
MODES=('winner','winner_confirm')
DDL="""
CREATE TABLE history(source TEXT,block INTEGER,frame INTEGER,rule TEXT,n INTEGER,prior REAL,score REAL,
 PRIMARY KEY(source,block,frame,rule)) WITHOUT ROWID;
CREATE TABLE grid(source TEXT,mode TEXT,rule TEXT,idx INTEGER,floor REAL,events TEXT,
 PRIMARY KEY(source,mode,rule,idx)) WITHOUT ROWID;
CREATE TABLE tests(target TEXT,mode TEXT,rule TEXT,cost INTEGER,donor TEXT,idx INTEGER,
 PRIMARY KEY(target,mode,rule,cost),FOREIGN KEY(donor,mode,rule,idx) REFERENCES grid) WITHOUT ROWID;
"""


def context(db,workers,peaks,name):
    raw=peaks.execute("""SELECT frame,t_s,score FROM exposures LEFT JOIN candidates
             USING(source,frame) WHERE source=? AND (rank=1 OR rank IS NULL) ORDER BY frame""",(name,))
    base=list(raw)
    updated={(b,i):s for b,i,s in workers.execute("""SELECT block,frame,score FROM changes WHERE
                          source=? AND workers=2 AND rank=1""",(name,))}
    result={}
    for b in range(6):
        stream=[(i,t,updated.get((b,i),s)) for i,t,s in base]
        for rule,h in SPANS.items():
            if h is None:
                continue
            for (i,n,prior),(_,_,s) in zip(history(stream,h),stream,strict=True):
                result[b,i,rule]=(prior,s)
                db.execute('INSERT INTO history VALUES (?,?,?,?,?,?,?)',(name,b,i,rule,n,prior,s))
    return result


def grid(db,src,name,mode,lookup):
    reviews=list(src.execute("""SELECT block,frame,result,score,delivery FROM reviews
         WHERE source=? AND workers=2 AND policy='fifo' AND mode=? ORDER BY block,frame""",(name,mode)))
    if (any(d!='ontime' for b,i,r,s,d in reviews) or sum(r!='uncertain' for b,i,r,s,d in reviews)!=114):
        raise ValueError('different review schedule')
    result={}
    for rule in SPANS:
        result[rule]={}
        for idx,floor in enumerate(FLOORS if rule=='absolute' else LEVELS):
            events=[]
            for b,i,y,score,_ in reviews:
                prior,top=lookup[b,i,rule if rule!='absolute' else 'recent']
                if score is not None and score!=top:
                    raise ValueError('review did not use top rank')
                reason=screen(score,prior,rule,floor) if floor is not None else (
                    'accepted' if score is not None else 'unconfirmed')
                accepted=reason=='accepted'
                if y=='uncertain':
                    value='uncertain_issued' if accepted else 'uncertain_other'
                else:
                    value=y if accepted else reason
                events.append(value)
            result[rule][idx]=(floor,Counter(events),events)
            db.execute('INSERT INTO grid VALUES (?,?,?,?,?,?)',
                       (name,mode,rule,idx,floor,json.dumps(events)))
    return result


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src,read(a.workers) as workers,read(a.peaks) as peaks:
        parent={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='clip_choice_v1' or any(parent['hashes'][k]!=own[k] for k in
                ('workers','peaks','clip_choice','clip_choice_study','anchor_comparison','frozen_pairs'))):
            raise ValueError('different scoring inputs')
        config=dict(workers=2,policy='fifo',modes=MODES,spans=SPANS,relative=LEVELS,
                    absolute=FLOORS,penalties=COSTS,minimum=5)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('settings',json.dumps(config))])
        data={}
        for name, in src.execute('SELECT DISTINCT source FROM reviews ORDER BY source'):
            stop()
            lookup=context(db,workers,peaks,name)
            data[name]={mode:grid(db,src,name,mode,lookup) for mode in MODES}
        for name in data:
            donor,=set(data)-{name}
            for mode in MODES:
                for cost in COSTS:
                    for rule in SPANS:
                        train={j:c for j,(floor,c,events) in data[donor][mode][rule].items()}
                        idx=choose(train,cost)
                        floor,counts,events=data[name][mode][rule][idx]
                        if rule=='absolute':
                            reference=events
                        db.execute('INSERT INTO tests VALUES (?,?,?,?,?,?)',(name,mode,rule,cost,donor,idx))
                        rows.append(dict(target=name,donor=donor,mode=mode,penalty=cost,rule=rule,
                            floor=floor,reviews=19,repeats=6,
                            **{k:counts[k] for k in ('correct','wrong','unconfirmed','warmup',
                                         'precision','screened','uncertain_issued','uncertain_other')},
                            **transitions(reference,events)))
    if len(rows)!=80 or db.execute('SELECT count(*) FROM history').fetchone()!=(829*6*3,):
        raise ValueError('missing cross-recording decisions')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','workers','peaks','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(source=a.source,workers=a.workers,peaks=a.peaks)
    for k in ('relative_peak','relative_study','clip_choice','clip_choice_study','anchor_comparison',
              'frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    rows=[]
    create(a,'relative_peak_v1',files,lambda db,stop:run(a,db,stop,rows))
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
