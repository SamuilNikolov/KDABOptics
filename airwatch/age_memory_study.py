"""Measure the cost of assuming temporarily constant hidden age on timed KDAB tracks."""
import numpy as np

from .age_envelope import CAMERA,CAP,NOISE,project
from .age_memory import CODES,POLICIES,filter_age
from .distinct_study import read
from .independent_votes import apply
from .rolling_evidence import CHANGE,N,PRE
from .rolling_study import randomize
from .screen_report import counts
from .screen_study import pack,unpack,votes
from .screen_vote import SHIFTS,STATUS
from .share_range import CASES,RANGES
from .trial_archive import execute,inherit

TREATMENTS=(('share50','known50'),('share10','known10'),('share50','max50'),
            ('clean','max50'),('shared','known50'))
CHECKS=('source','age_envelope','share_range','screen_study','screen_vote','independent_votes',
        'rolling_study','rolling_evidence','screen_report','transition_clock','distinct_reports')
DDL="""
CREATE TABLE windows(profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,policy TEXT,
 low_s BLOB,high_s BLOB,code BLOB,reset BLOB,n BLOB,
 PRIMARY KEY(profile,peak_ms,fault,rule,policy)) WITHOUT ROWID;
CREATE TABLE actions(id INTEGER,profile TEXT,peak_ms INTEGER,fault TEXT,rule TEXT,policy TEXT,votes BLOB,
 PRIMARY KEY(id,profile,peak_ms,fault,rule,policy),
 FOREIGN KEY(profile,peak_ms,fault,rule,policy) REFERENCES windows) WITHOUT ROWID;
"""


def diagnostics(window,truth):
    after=np.arange(N)>=CHANGE
    out={'slots_'+k:int(((window.status==n)&after).sum()) for n,k in enumerate(CODES)}
    used=(window.status<=1)&after
    miss=used&((window.lo>truth-CAMERA+1.e-10)|(window.hi<truth+CAMERA-1.e-10))
    width=window.hi-window.lo
    out.update(resets=int((window.reset&after).sum()),multiple=int((used&(window.n>1)).sum()),
               missed_age=int(miss.sum()),missed_tag=int((miss&(window.status==0)).sum()),
               missed_bridge=int((miss&(window.status==1)).sum()),
               width_ms=round(1000.*float(width[used].mean()),5) if used.any() else None)
    return out


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src,read(a.previous) as reference:
        settings=dict(cases=CASES,treatments=TREATMENTS,policies=POLICIES,codes=CODES,
                      ranges=RANGES,cap_s=CAP,noise_s=NOISE,camera_s=CAMERA,shifts_m=SHIFTS)
        inherit(db,reference,'share_range_v1',settings,CHECKS)
        t,age,primary,_,_,kept,_,_=randomize()
        for name,ms in CASES:
            raw=src.execute("""SELECT id,status,reported_m,station_m,speed_mps,relative_s
                 FROM packets JOIN optics USING(id) WHERE profile=? AND peak_ms=? ORDER BY id""",(name,ms))
            samples={i:(unpack(status)==STATUS.index('used'),[unpack(x,dtype='<f8') for x in values])
                     for i,status,*values in raw}
            if len(samples)!=15:
                raise ValueError('missing takes')
            x,y=src.execute('SELECT extra_s,epoch_s FROM timelines WHERE profile=? AND peak_ms=?',
                            (name,ms)).fetchone()
            extra=unpack(x,dtype='<f8')
            if not np.array_equal(t-age-extra,unpack(y,dtype='<f8')):
                raise ValueError('different timing grid')
            for fault,rule in TREATMENTS:
                key=name,ms,fault,rule
                tag=unpack(reference.execute('''SELECT tag_s FROM timings
                     WHERE profile=? AND peak_ms=? AND fault=?''',key[:3]).fetchone()[0],dtype='<f8')
                controls={i:votes(v) for i,v in reference.execute("""SELECT id,votes FROM actions
                          WHERE profile=? AND peak_ms=? AND fault=? AND rule=?""",key)}
                if set(controls)!=set(samples):
                    raise ValueError('different parent arms')
                for policy in POLICIES:
                    stop()
                    w=filter_age(primary,tag,kept,rule,policy)
                    db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (*key,policy,pack(w.lo,'<f8'),pack(w.hi,'<f8'),pack(w.status,'u1'),
                                pack(w.reset,'u1'),pack(w.n,'u1')))
                    observed=[]
                    for i,(present,inputs) in samples.items():
                        # Borrow time only. A new received position is always required for a vote.
                        labels=apply(project(inputs,(w.lo,w.hi,w.reset)),present,'pair3')
                        if policy=='single' and not np.array_equal(labels,controls[i]):
                            raise ValueError('different one-slot decisions')
                        db.execute('INSERT INTO actions VALUES (?,?,?,?,?,?,?)',
                                   (i,*key,policy,pack(labels,'i1')))
                        observed.append(labels[:,1,:,PRE:])
                    outcome=np.concatenate(observed,axis=1)
                    if policy=='single':
                        base=outcome
                    d=diagnostics(w,age+extra)
                    for j,shift in enumerate(SHIFTS):
                        rows.append(dict(profile=name,peak_ms=ms,fault=fault,rule=rule,policy=policy,
                            shift_m=shift,**d,**counts(outcome[j],base[j],shift)))
            db.commit()
            print('Verified',name,ms,flush=True)
    if db.execute('SELECT count(*) FROM actions').fetchone()!=(15*len(CASES)*len(TREATMENTS)*len(POLICIES),):
        raise ValueError('incomplete decisions')


if __name__=='__main__':
    execute(__doc__,'age_memory_v1',('source','previous'),
            ('age_memory','age_memory_study',*CHECKS[1:]),run)
