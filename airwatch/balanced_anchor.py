"""Reweight the same report histories by recording, passage and aircraft seed."""
import argparse
from collections import Counter,defaultdict
import json
from math import fsum, isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from datetime import datetime,timezone

from .anchor_comparison import write
from .check_bounded_anchor import METHODS, PROFILES
from .field_scale import digest

SCOPES=('within','across')
WEIGHTS=('draw','recording','passage','seed')
FIELDS=('mae_m','bias_m','false_zero','minus15','plus15','minus25','plus25','minus40','plus40')
DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE recordings(id INTEGER PRIMARY KEY,seed TEXT,start_s REAL,source TEXT UNIQUE,sky TEXT,
 config TEXT,bundled INTEGER,guarded INTEGER);
CREATE TABLE membership(id INTEGER REFERENCES recordings,draw INTEGER,bundled INTEGER,guarded INTEGER,
 shared INTEGER,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE scores(scope TEXT,id INTEGER REFERENCES recordings,profile TEXT,method TEXT,n INTEGER,
 mae_m REAL,bias_m REAL,false_zero REAL,minus15 REAL,plus15 REAL,minus25 REAL,plus25 REAL,
 minus40 REAL,plus40 REAL,PRIMARY KEY(scope,id,profile,method)) WITHOUT ROWID;
CREATE TABLE mass(scope TEXT,profile TEXT,weighting TEXT,omitted TEXT,id INTEGER REFERENCES recordings,
 share REAL,PRIMARY KEY(scope,profile,weighting,omitted,id)) WITHOUT ROWID;
"""


def weights(counts,unit):
    """Return total mass per nonempty recording. Key is (seed, start, recording)."""
    if unit not in WEIGHTS or not counts or min(counts.values())<=0:
        raise ValueError('bad weighting or empty cell')
    if unit=='draw':
        n=sum(counts.values())
        return {k:v/n for k,v in counts.items()}
    if unit=='recording':
        return {k:1/len(counts) for k in counts}
    members=Counter(k[:2] for k in counts)
    passages=Counter(k[0] for k in members)
    if unit=='passage':
        return {k:1/(len(members)*members[k[:2]]) for k in counts}
    return {k:1/(len(passages)*passages[k[0]]*members[k[:2]]) for k in counts}


def values(lo,hi):
    if not isfinite(lo) or not isfinite(hi) or lo>hi:
        raise ValueError('bad report interval')
    center=(lo+hi)/2
    return (abs(center),center,lo>=20 or hi<=-20,
            *(v for shift in (15,25,40) for v in (hi-shift<=-20,lo+shift>=20)))


def rows(db,source,stop):
    groups=list(source.execute("""SELECT b.id,g.id,b.seed,b.start_s,b.source,b.sky,b.config
          FROM takes b JOIN takes g USING(seed,start_s,source,sky,config,cohort,aircraft)
          WHERE b.profile='bundled' AND g.profile='guarded' ORDER BY b.id"""))
    if len(groups)!=55:
        raise ValueError('unpaired recordings')
    data=defaultdict(dict)
    for i,(b,g,seed,start,sha,sky,config) in enumerate(groups,1):
        stop()
        db.execute('INSERT INTO recordings VALUES (?,?,?,?,?,?,?,?)',(i,seed,start,sha,sky,config,b,g))
        block=defaultdict(dict)
        for idx,m,d,lo,hi in source.execute(
                'SELECT id,method,draw,low_m,high_m FROM draws WHERE id IN (?,?)',(b,g)):
            if (lo is None)!=(hi is None) or m not in METHODS or not 0<=d<256:
                raise ValueError('bad trial')
            block[d]['bundled' if idx==b else 'guarded',m]=None if lo is None else values(lo,hi)
        arms=defaultdict(list)
        for d in range(256):
            pair=block[d]
            if len(pair)!=2*len(METHODS):
                raise ValueError('incomplete draw')
            valid={p:all(pair[p,m] is not None for m in METHODS) for p in PROFILES}
            both=all(valid.values())
            db.execute('INSERT INTO membership VALUES (?,?,?,?,?)',(i,d,valid['bundled'],valid['guarded'],both))
            for (profile,m),metrics in pair.items():
                if valid[profile]:
                    arms['within',profile,m].append(metrics)
                if both:
                    arms['across',profile,m].append(metrics)
        for scope in SCOPES:
            for p in PROFILES:
                n=len(arms[scope,p,'anchor'])
                scores={}
                for m in METHODS:
                    obs=arms[scope,p,m]
                    if len(obs)!=n:
                        raise ValueError('unequal support')
                    means=tuple(fsum(col)/n for col in zip(*obs,strict=True)) if n else (None,)*len(FIELDS)
                    scores[m]=means
                    db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(scope,i,p,m,n,*means))
                if n:
                    data[scope,p][seed,start,i]=(n,scores)
    for scope in SCOPES:
        for p in PROFILES:
            subset=data[scope,p]
            seeds=sorted({k[0] for k in subset})
            if len(seeds)!=5 or len({k[:2] for k in subset})!=9:
                raise ValueError('missing supported cluster')
            for unit in WEIGHTS:
                sets=[]
                for omit in [None,*seeds]:
                    mass=weights({k:n for k,(n,_) in subset.items() if k[0]!=omit},unit)
                    if abs(fsum(mass.values())-1)>1e-10:
                        raise ValueError('invalid mass')
                    sets.append(mass)
                    db.executemany('INSERT INTO mass VALUES (?,?,?,?,?,?)',
                        ((scope,p,unit,omit or '',k[2],w) for k,w in mass.items()))
                for m in METHODS:
                    def collect(w,method,j):
                        return fsum(u*subset[k][1][method][j] for k,u in w.items())
                    full=sets[0]
                    stats={k:collect(full,m,j) for j,k in enumerate(FIELDS)}
                    diffs=[collect(w,m,0)-collect(w,'anchor',0) for w in sets]
                    stats.update(delta_m=diffs[0],omit_min_m=min(diffs[1:]),omit_max_m=max(diffs[1:]))
                    yield dict(scope=scope,profile=p,method=m,weighting=unit,seeds=len(seeds),
                           passages=len({k[:2] for k in subset}),recordings=len(subset),
                           usable=sum(n for n,_ in subset.values()),scheduled=len(groups)*256,
                           **{k:round(v,8) for k,v in stats.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('source','database','summary'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--stop-dir',type=Path,action='append',default=[])
    parser.add_argument('--until',type=datetime.fromisoformat)
    a=parser.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        parser.error('fresh SQLite and CSV paths and a timezone-aware deadline required')
    def stop():
        if (any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir]) or
                a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stop requested')
    stop()
    source=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        parent={k:json.loads(v) for k,v in source.execute('SELECT * FROM meta')}
        if parent['study']!='bounded_anchor_v1' or tuple(parent['rules']['methods'])!=METHODS:
            raise ValueError('wrong input')
        info=dict(study='balanced_anchor_v1',parent=digest(a.source),metadata=parent,
            code={name:digest(Path(__file__).with_name(name)) for name in
                  ('balanced_anchor.py','check_bounded_anchor.py','anchor_comparison.py')},
            created=datetime.now(timezone.utc).isoformat(),units='metres and fractions')
        with TemporaryDirectory(dir=a.database.parent) as tmp:
            path=Path(tmp)/'study.sqlite'
            db=sqlite3.connect(path)
            try:
                db.executescript('PRAGMA user_version=1; PRAGMA foreign_keys=ON;'+DDL)
                db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
                results=list(rows(db,source,stop))
                db.commit()
                if (db.execute('PRAGMA quick_check').fetchone()!=('ok',) or len(results)!=96 or
                        db.execute('PRAGMA foreign_key_check').fetchone() or info['parent']!=digest(a.source)):
                    raise ValueError('source change or integrity failure')
            finally:
                db.close()
            stop()
            if a.database.exists():
                raise FileExistsError(a.database)
            path.rename(a.database)
    finally:
        source.close()
    write(a.summary,results)
    print('Created',len(results),'matched summaries')


if __name__=='__main__':
    main()
