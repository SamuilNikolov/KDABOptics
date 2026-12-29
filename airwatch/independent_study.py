"""Re-evaluate a sparse independent source clock under matched freshness stresses."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .freshness_cases import plans
from .frozen_pairs import create
from .independent_votes import RULES,apply
from .rolling_evidence import N,PRE
from .rolling_study import DRAWS
from .screen_report import counts
from .screen_study import pack,unpack,votes
from .screen_vote import SHIFTS,STATUS

DDL="""
CREATE TABLE responses(id INTEGER,profile TEXT,peak_ms INTEGER,method TEXT,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,method)) WITHOUT ROWID;
"""
ARMS=('sparse','independent_only',*RULES)


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src:
        parent={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='freshness_cases_v1' or
            any(parent['hashes'][k]!=own[k] for k in ('screen_study','screen_vote','distinct_reports',
                                                     'transition_clock','rolling_evidence','freshness_cases'))):
            raise ValueError('different replay inputs')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                                                       ('rules',json.dumps(RULES))])
        for name,ms in plans():
            stop()
            records=list(src.execute("""SELECT id,status,interval,votes FROM evidence JOIN optics USING(id)
                     WHERE profile=? AND peak_ms=? AND clock='independent_only' ORDER BY id""",(name,ms)))
            if len(records)!=15:
                raise ValueError('unmatched recordings')
            for i,status,b,control in records:
                tagged=unpack(b,(DRAWS,N,2),'<f8')
                present=unpack(status)==STATUS.index('used')
                if not np.array_equal(apply(tagged,np.isfinite(tagged[...,0]),'pair3'),votes(control)):
                    raise ValueError('different prior confirmations')
                for method in RULES:
                    result=apply(tagged,present,method)
                    db.execute('INSERT INTO responses VALUES (?,?,?,?,?)',
                               (i,name,ms,method,pack(result,'i1')))
            db.commit()
    if db.execute('SELECT count(*) FROM responses').fetchone()!=(15*25*len(RULES),):
        raise ValueError('incomplete replay')


def collect(db,src):
    ids=[i for i, in src.execute('SELECT id FROM takes ORDER BY id')]
    if len(ids)!=15:
        raise ValueError('wrong replay set')
    for name,ms in plans():
        for method in ARMS:
            table,column=('evidence','clock') if method not in RULES else ('responses','method')
            base=src if method not in RULES else db
            rows=list(base.execute(f'''SELECT id,votes FROM {table} WHERE profile=? AND peak_ms=?
                                     AND {column}=? ORDER BY id''',(name,ms,method)))
            if [i for i,_ in rows]!=ids:
                raise ValueError('unmatched schedules')
            data=np.concatenate([votes(r)[:,1,:,PRE:] for _,r in rows],axis=1)
            if method=='sparse':
                reference=data
            for j,m in enumerate(SHIFTS):
                yield dict(profile=name,peak_ms=ms,method=method,shift_m=m,recordings=len(ids),
                           **counts(data[j],reference[j],m))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(source=a.source)
    for k in ('independent_votes','independent_study','screen_vote','screen_study','screen_report',
              'freshness_cases','distinct_reports','rolling_evidence','transition_clock',
              'anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'independent_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db,read(a.source) as src:
        write(a.csv,list(collect(db,src)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
