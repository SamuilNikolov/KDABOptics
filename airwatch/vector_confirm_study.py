"""Compare repeated packet evidence against the original four-report mean."""
import numpy as np

from .distinct_study import read
from .lag_study import SIZE,paired
from .target_age import DRAWS,METHODS,SHIFTS
from .target_age_study import average,metrics
from .trial_archive import execute,inherit
from .turn_study import pack,unpack
from .vector_confirm import CODES,CUT,RULES,compare,tally

DDL="""
CREATE TABLE trajectories(id INTEGER,scenario TEXT,path TEXT,shift TEXT,method TEXT,
 vector BLOB,n BLOB,PRIMARY KEY(id,scenario,path,shift,method)) WITHOUT ROWID;
CREATE TABLE responses(id INTEGER,scenario TEXT,path TEXT,shift TEXT,method TEXT,rule TEXT,
 code BLOB,support BLOB,PRIMARY KEY(id,scenario,path,shift,method,rule),
 FOREIGN KEY(id,scenario,path,shift,method) REFERENCES trajectories) WITHOUT ROWID;
"""


def aggregate(stats,base):
    ok=stats['usable']
    matched=ok&base['usable']
    event=stats['event']
    ref=base['event']
    out={k:int(v.sum()) for k,v in stats.items()}
    out.update(scheduled=len(ok),lost_support=int((base['usable']&~ok).sum()),
               matched=int(matched.sum()),matched_reference=int((matched&ref).sum()),
               matched_event=int((matched&event).sum()),new_event=int((event&~ref).sum()),
               lost_event=int((ref&~event).sum()),lost_without_support=int((ref&~ok).sum()),
               first_without_final=int((stats['first_event']&~event).sum()),
               late_event=int((event&~stats['first_event']).sum()))
    return out


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src:
        parent=inherit(db,src,'target_age_v1',dict(codes=CODES,rules=RULES,cut_m=CUT),
                       ('lag_study','target_age','target_age_study','turn_study'))
        for path in ('turn','straight'):
            for case in parent['settings']['cases']:
                stop()
                for shift,metres in SHIFTS.items():
                    for method in METHODS:
                        key=case,path,shift,method
                        raw=list(src.execute("""SELECT id,residual,status,change FROM outcomes
                            JOIN reports USING(id,scenario,path,shift) WHERE scenario=? AND path=?
                             AND shift=? AND method=? ORDER BY id""",key))
                        if [i for i,*_ in raw]!=list(range(1,11)):
                            raise ValueError('missing target')
                        r=np.concatenate([unpack(b,(SIZE,4,2),'<f8') for _,b,_,_ in raw])
                        seen=np.concatenate([unpack(b,(SIZE,4),'u1')==0 for _,_,b,_ in raw])
                        if not np.array_equal(np.isfinite(r).all(2),seen):
                            raise ValueError('different eligibility')
                        truth=np.concatenate([paired(unpack(t,(DRAWS,4,2),'<f8')) for _,_,_,t in raw])
                        for rule in RULES:
                            seq=compare(r,rule)
                            stats=tally(seq,truth,metres)
                            if rule=='mean1':
                                base=stats
                                control=metrics(average(r,seen),average(truth,seen),shift)
                                for label,expected in zip(('usable','event','reverse'),control,strict=True):
                                    if not np.array_equal(expected,stats[label]):
                                        raise ValueError('changed parent classification')
                            for i,*_ in raw:
                                sl=slice((i-1)*SIZE,i*SIZE)
                                if rule=='mean1':
                                    db.execute('INSERT INTO trajectories VALUES (?,?,?,?,?,?,?)',
                                        (i,*key,pack(seq.vector[sl],'<f8'),pack(seq.n[sl],'u1')))
                                db.execute('INSERT INTO responses VALUES (?,?,?,?,?,?,?,?)',
                                    (i,*key,rule,pack(seq.status[sl],'u1'),pack(seq.support[sl],'u1')))
                            rows.append(dict(path=path,scenario=case,shift=shift,method=method,rule=rule,
                                             **aggregate(stats,base)))
                db.commit()
    if db.execute('SELECT count(*) FROM responses').fetchone()!=(1920*len(RULES),):
        raise ValueError('incomplete comparison')


if __name__=='__main__':
    execute(__doc__,'vector_confirmation_v1',('source',),
            ('vector_confirm','vector_confirm_study','lag_study','target_age',
             'target_age_study','turn_study'),run)
