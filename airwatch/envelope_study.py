"""Replay external limits on common clock error without observing the injected delay."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .age_envelope import CAMERA,CAP,LIMITS,NOISE,bounds,project
from .age_fault_study import metadata
from .age_faults import CASES
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .independent_votes import apply
from .rolling_evidence import CHANGE,N,PRE
from .rolling_study import DRAWS,randomize
from .screen_report import counts
from .screen_study import pack,unpack,votes
from .screen_vote import SHIFTS,STATUS

FAULTS=('clean','short100','long100','share10','share50','shared')
DDL="""
CREATE TABLE windows(profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,
 low_s BLOB,high_s BLOB,conflict BLOB,PRIMARY KEY(profile,peak_ms,fault,rule)) WITHOUT ROWID;
CREATE TABLE actions(id INTEGER,profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,fault,rule),
 FOREIGN KEY(profile,peak_ms,fault,rule) REFERENCES windows) WITHOUT ROWID;
"""


def run(a,db,stop,output):
    db.executescript(DDL)
    with read(a.source) as src,read(a.faults) as faults:
        prior=metadata(faults)
        own=metadata(db)['hashes']
        if (prior['study']!='age_faults_v1' or prior['hashes']['source']!=own['source']
                or any(prior['hashes'][k]!=own[k] for k in
                       ('age_fault_study','age_faults','screen_study','rolling_study','independent_votes',
                        'screen_vote','screen_report','distinct_reports','transition_clock','rolling_evidence'))
                or prior['settings']['shifts_m']!=list(SHIFTS)):
            raise ValueError('incompatible source')
        settings=dict(rules=LIMITS,cap_s=CAP,noise_s=NOISE,camera_s=CAMERA,
                      faults=FAULTS,cases=CASES,method='pair3')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(prior)),
                                                       ('settings',json.dumps(settings))])
        t,_,primary,_,_,kept,_,_=randomize()
        for name,ms in CASES:
            raw=src.execute("""SELECT id,status,reported_m,station_m,speed_mps,relative_s
                 FROM packets JOIN optics USING(id) WHERE profile=? AND peak_ms=? ORDER BY id""",(name,ms))
            samples={i:(unpack(status)==STATUS.index('used'),[unpack(x,dtype='<f8') for x in values])
                     for i,status,*values in raw}
            if len(samples)!=15:
                raise ValueError('wrong take count')
            epoch=src.execute('SELECT epoch_s FROM timelines WHERE profile=? AND peak_ms=?',(name,ms))
            truth=t-unpack(epoch.fetchone()[0],dtype='<f8')
            for fault in FAULTS:
                key=name,ms,fault
                tag=unpack(faults.execute('''SELECT observed_s FROM ages WHERE profile=? AND peak_ms=?
                           AND fault=?''',key).fetchone()[0],dtype='<f8')
                parent={i:votes(x) for i,x in faults.execute("""SELECT id,votes FROM decisions
                    WHERE profile=? AND peak_ms=? AND fault=? AND method='pair3'""",key)}
                if list(sorted(parent))!=list(samples):
                    raise ValueError('missing parent decisions')
                eligible=kept&np.isfinite(tag)&(np.arange(N)>=CHANGE)
                for rule in LIMITS:
                    stop()
                    limits=bounds(primary,tag,rule)
                    lo,hi,bad=limits
                    db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?)',
                               (*key,rule,pack(lo,'<f8'),pack(hi,'<f8'),pack(bad,'u1')))
                    observed=[]
                    for i,(present,inputs) in samples.items():
                        result=apply(project(inputs,limits),present,'pair3')
                        if rule=='anchor' and not np.array_equal(result,parent[i]):
                            raise ValueError('different baseline votes')
                        db.execute('INSERT INTO actions VALUES (?,?,?,?,?,?)',
                                   (i,*key,rule,pack(result,'i1')))
                        observed.append(result[:,1,:,PRE:])
                    decisions=np.concatenate(observed,axis=1)
                    if rule=='anchor':
                        base=decisions
                    usable=eligible&~bad
                    # Diagnostics are evaluated after all votes. Check the full camera margin.
                    missed=usable&((truth-CAMERA<lo-1.e-10)|(truth+CAMERA>hi+1.e-10))
                    info=dict(profile=name,peak_ms=ms,fault=fault,rule=rule,recordings=len(samples),
                              tags=int(eligible.sum()),conflicts=int((eligible&bad).sum()),
                              missed_age=int(missed.sum()),
                              mean_width_ms=round(float(1000.*(hi-lo)[usable].mean()),4)
                                  if usable.any() else None)
                    for j,m in enumerate(SHIFTS):
                        output.append(dict(**info,shift_m=m,**counts(decisions[j],base[j],m)))
                db.commit()
            print('Verified',name,ms,flush=True)
    if db.execute('SELECT count(*) FROM actions').fetchone()!=(15*len(CASES)*len(FAULTS)*len(LIMITS),):
        raise ValueError('incomplete age evaluation')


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
    for k in ('age_envelope','envelope_study','age_fault_study','age_faults','screen_study',
              'rolling_study','screen_vote','screen_report','distinct_reports','transition_clock',
              'independent_votes','rolling_evidence','anchor_comparison','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    output=[]
    create(a,'envelope_v1',files,lambda db,stop:run(a,db,stop,output))
    write(a.csv,output)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
