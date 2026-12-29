"""Passage sensitivity and paired timing-noise resampling for the moving KDAB studies."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .age_fault_study import metadata
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .rolling_evidence import PRE
from .rolling_study import DRAWS
from .screen_study import pack,votes
from .screen_vote import SHIFTS
from .timing_groups import compare,flags,layout,multiplicities

SEED=485822
REPEATS=4096
DDL="""
CREATE TABLE groups(group_idx INTEGER,sky_idx INTEGER,id INTEGER UNIQUE,
 PRIMARY KEY(group_idx,sky_idx)) WITHOUT ROWID;
CREATE TABLE resampling(weights BLOB);
CREATE TABLE experiments(test INTEGER PRIMARY KEY,reference TEXT,alternative TEXT,
 UNIQUE(reference,alternative));
CREATE TABLE contrasts(test INTEGER REFERENCES experiments,shift_m INTEGER,metric TEXT,
 population TEXT,paired BLOB,omissions TEXT,
 PRIMARY KEY(test,shift_m,metric,population)) WITHOUT ROWID;
"""


def comparisons():
    for ms in (100,250,500,1500):
        yield ('primary',0),('primary',ms)
    for ms in (500,1500):
        clean='pair3',ms,'clean'
        for rule in ('primary','sparse','verified'):
            yield (rule,ms),clean
        for fault in ('short100','long100','gap3','share10','share50','shared'):
            yield clean,('pair3',ms,fault)
        for method in ('pad2','triple4'):
            yield clean,(method,ms,'clean')
            yield ('pair3',ms,'shared'),(method,ms,'shared')


def load(src,faults,order,key):
    method,ms,*fault=key
    if fault:
        rows=faults.execute("""SELECT id,votes FROM decisions
            WHERE profile='sustained' AND peak_ms=? AND fault=? AND method=?""",(ms,*fault,method))
    else:
        rows=src.execute("""SELECT id,votes FROM evidence WHERE profile=? AND peak_ms=?
            AND clock=?""",('sustained' if ms else 'none',ms,method))
    data={i:votes(x)[:,1,:,PRE:] for i,x in rows}
    if sorted(data)!=sorted(i for row in order for i in row):
        raise ValueError('different takes')
    return np.stack([[data[i] for i in row] for row in order],axis=1).swapaxes(0,2)


def run(a,db,stop,output):
    db.executescript(DDL)
    with read(a.source) as src,read(a.faults) as faults:
        prior=metadata(faults)
        own=metadata(db)['hashes']
        if (prior['study']!='age_faults_v1' or prior['hashes']['source']!=own['source']
                or any(prior['hashes'][k]!=own[k] for k in
                       ('age_fault_study','screen_study','rolling_study','screen_vote','rolling_evidence'))
                or prior['settings']['shifts_m']!=list(SHIFTS)):
            raise ValueError('unmatched prior trial')
        order=layout(src.execute('SELECT id,aircraft,start_s,sky FROM takes'))
        if len(order)!=5 or len(order[0])!=3:
            raise ValueError('expected five passages, three skies')
        db.executemany('INSERT INTO groups VALUES (?,?,?)',
                       [(g,w,i) for g,ids in enumerate(order) for w,i in enumerate(ids)])
        w=multiplicities(SEED,DRAWS,REPEATS)
        if np.any(w.sum(1)!=DRAWS) or w.max()>255:
            raise ValueError('invalid draw counts')
        db.execute('INSERT INTO resampling VALUES (?)',(pack(w,'u1'),))
        settings=dict(seed=SEED,repeats=REPEATS,draws=DRAWS,shifts_m=SHIFTS)
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        for test,(left,right) in enumerate(comparisons()):
            stop()
            before,after=(':'.join(map(str,key)) for key in (left,right))
            db.execute('INSERT INTO experiments VALUES (?,?,?)',(test,before,after))
            arms=[load(src,faults,order,key) for key in (left,right)]
            if any(x.shape!=(len(SHIFTS),5,3,DRAWS,7) for x in arms):
                raise ValueError('incorrect grouping')
            for j,m in enumerate(SHIFTS):
                a1,b1=[flags(x[j],m) for x in arms]
                common=a1['supported']&b1['supported']
                for population,mask in [('scheduled',np.ones_like(common)),('both_supported',common)]:
                    for metric in a1:
                        if ((metric=='opposite' and abs(m)<20)
                                or (metric=='supported' and population=='both_supported')):
                            continue
                        result,rows,diff=compare(a1[metric],b1[metric],mask,w)
                        code=np.where(mask,diff,2)
                        db.execute('INSERT INTO contrasts VALUES (?,?,?,?,?,?)',
                            (test,m,metric,population,pack(code,'i1'),json.dumps(rows)))
                        output.append(dict(reference=before,alternative=after,shift_m=m,metric=metric,
                                           population=population,**result))
            db.commit()
    if db.execute('SELECT count(*) FROM contrasts').fetchone()!=(len(list(comparisons()))*57,):
        raise ValueError('incomplete comparison set')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','faults','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files=dict(source=a.source,faults=a.faults)
    for k in ('timing_group_study','timing_groups','passage_sensitivity','age_fault_study',
              'screen_study','rolling_study','screen_vote','rolling_evidence','anchor_comparison',
              'frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    output=[]
    create(a,'timing_groups_v1',files,lambda db,stop:run(a,db,stop,output))
    write(a.csv,output)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
