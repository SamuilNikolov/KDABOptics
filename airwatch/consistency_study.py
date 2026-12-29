"""Paired quality screens for all original, supported and missing KDAB optical fits."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .bounded_anchor import apply
from .distinct_study import read
from .field_scale import digest
from .fit_consistency import RULES, assess
from .frozen_pairs import create
from .moving_audit import Q

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT,first_slot INTEGER,
 rig TEXT,original_id INTEGER,overlap INTEGER,UNIQUE(rig,source,profile));
CREATE TABLE checks(id INTEGER REFERENCES takes,tick INTEGER,t_s REAL,status TEXT,n INTEGER,
 used INTEGER,scatter_m REAL,forecast_m REAL,recent_m REAL,split_m REAL,combined_m REAL,
 keep_mask INTEGER,short_mask INTEGER,PRIMARY KEY(id,tick)) WITHOUT ROWID;
CREATE TABLE scores(id INTEGER,tick INTEGER,position_m REAL,vertical_m REAL,ground_speed_mps REAL,
 track_deg REAL,PRIMARY KEY(id,tick),FOREIGN KEY(id,tick) REFERENCES checks) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM checks JOIN scores USING(id,tick) JOIN takes USING(id);
"""


def masks(check):
    results=[check.decision(*rule) for rule in RULES]
    return tuple(sum(1<<k for k,item in enumerate(results) if item==reason)
                 for reason in ('keep','short'))


def process(db,src,take):
    i=take[0]
    db.execute('INSERT INTO takes VALUES ('+','.join('?'*len(take))+')',take)
    data=np.asarray(src.execute("""SELECT slot,x,y,z,dx,dy,dz FROM cues
                   WHERE id=? ORDER BY slot""",(i,)).fetchall(),float).reshape(-1,7)
    slots=data[:,0]
    x=apply(data[:,1:4],data[:,1:4]+data[:,4:7],'cap4')
    rows=src.execute("""SELECT tick,t_s,status,n,e,north,up,ve,vn,vu FROM epochs
                        WHERE id=? AND method='cap4' ORDER BY tick""",(i,))
    for (j,t),(tick,ts,status,n,*values) in zip(enumerate(Q),rows,strict=True):
        if (j,t)!=(tick,ts):
            raise ValueError('changed query schedule')
        row=[i,j,float(t),status,n]
        if status=='supported':
            s=round(t*30.)
            active=(slots>=s-60)&(slots<=s)
            if int(active.sum())!=n:
                raise ValueError('mismatched history length')
            quality=assess(slots[active]/30.,x[active],s/30.)
            np.testing.assert_allclose(quality.state.ravel(),values,rtol=0.,atol=1.e-7)
            row.extend((quality.used,quality.scatter,quality.forecast,quality.recent,
                        quality.split,quality.combined,*masks(quality)))
        else:
            if any(v is not None for v in values):
                raise ValueError('unscored estimate')
            row.extend([None]*6+[0,0])
        db.execute('INSERT INTO checks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',row)


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.source) as src, read(a.scores) as scorer:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        ref,truth,own=meta(src),meta(scorer),meta(db)['hashes']
        if (ref['study']!='cue_direction_v1' or truth['study']!='vector_study_v1'
            or truth['hashes']['source']!=own['source']
            or any(ref['hashes'][k]!=own[k] for k in ('bounded_anchor','stereo_stream'))):
            raise ValueError('unmatched source and scorer')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(ref)),
                       ('rules',json.dumps(RULES)),('point',json.dumps('cap4'))])
        for k,take in enumerate(src.execute('SELECT * FROM takes ORDER BY id'),1):
            if k%5==1:
                stop()
            process(db,src,take)
            if k%25==0:
                db.commit()
                print('Rebuilt',k,'of 125',flush=True)
        # No scoring data enter feature construction, masks or missing outcome flags.
        for i,tick,status,p,v,s,course in scorer.execute("""SELECT id,tick,status,position_m,
                 vertical_m,ground_speed_mps,track_deg FROM scores WHERE method='cap4'"""):
            if db.execute('SELECT status FROM checks WHERE id=? AND tick=?',(i,tick)).fetchone()!=(status,):
                raise ValueError('different optical availability')
            db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?)',(i,tick,p,v,s,course))
    if db.execute('SELECT count(*),count(position_m),sum(keep_mask & 1) FROM results').fetchone()!=(16375,8498,8498):
        raise ValueError('missing outcomes')


def gaps(kept):
    """Per-recording longest run of unavailable checks. Include leading or trailing gaps."""
    if kept.ndim!=2 or kept.dtype!=np.bool_:
        raise ValueError('expected a Boolean grid')
    streak=np.zeros(len(kept),int)
    longest=streak.copy()
    for col in kept.T:
        streak=np.where(col,0,streak+1)
        longest=np.maximum(longest,streak)
    return longest


def metrics(data):
    available,short,p,h,s,track=data.transpose(2,0,1)
    available=available.astype(int)
    short=short.astype(int)
    ok=np.isfinite(p)
    if (not np.array_equal(ok,(available&1)!=0) or (available&short).any() or
        ((short!=0)&~ok).any()):
        raise ValueError('invalid reasons')
    before=gaps(ok)
    for k,(rule,limit) in enumerate(RULES):
        keep=(available&(1<<k))!=0
        brief=(short&(1<<k))!=0
        withheld=ok&~keep
        now=gaps(keep)
        def count(v):
            return int(v.sum())
        def mean(v):
            out=np.abs(v[keep&np.isfinite(v)])
            return round(float(out.mean()),5) if len(out) else None
        yield dict(rule=rule,limit_m=limit,recordings=len(data),scheduled=ok.size,
                  supported=count(ok),retained=count(keep),short=count(brief),
                  inconsistent=count(withheld&~brief),under5=count(keep&(p<5.)),
                  lost_under5=count(withheld&(p<5.)),lost_under10=count(withheld&(p<10.)),
                  retained_ge20=count(keep&(p>=20.)),removed_ge20=count(withheld&(p>=20.)),
                  recording_outages=count((now==ok.shape[1])&(before<ok.shape[1])),
                  longer_gaps=count(now>before),max_added_ticks=int((now-before).max()),
                  position_m=mean(p),height_m=mean(h),ground_speed_mps=mean(s),track_deg=mean(track))


def summarize(db):
    if json.loads(db.execute("SELECT value FROM meta WHERE key='rules'").fetchone()[0])!=list(map(list,RULES)):
        raise ValueError('policy bits changed')
    for rig,profile in (('moving','guarded'),('fixed','guarded'),('fixed','bundled')):
        recordings=list(db.execute('SELECT id,config,sky FROM takes WHERE rig=? AND profile=? ORDER BY id',
                                   (rig,profile)))
        rows=list(db.execute("""SELECT id,tick,keep_mask,short_mask,position_m,vertical_m,
            ground_speed_mps,track_deg FROM results WHERE rig=? AND profile=? ORDER BY id,tick""",
            (rig,profile)))
        if [r[:2] for r in rows]!=[(i,j) for i,_,_ in recordings for j in range(len(Q))]:
            raise ValueError('unpaired or unordered recordings')
        data=np.asarray([r[2:] for r in rows],float).reshape(len(recordings),len(Q),6)
        groups={}
        for j,(_,config,sky) in enumerate(recordings):
            keys=['all','config_'+config,'sky_'+sky]
            if config!='raised':
                keys.append('excluding_raised')
            else:
                keys.append('raised_'+sky)
            for key in keys:
                groups.setdefault(key,[]).append(j)
        for key,indices in groups.items():
            for m in metrics(data[indices]):
                yield dict(rig=rig,profile=profile,subset=key,**m)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','scores','output','csv'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh files required')
    files=dict(source=a.source,scores=a.scores)
    for name in ('consistency_study','fit_consistency','bounded_anchor','stereo_stream',
                 'frozen_pairs','moving_audit','anchor_comparison'):
        files[name]=Path(__file__).with_name(name+'.py')
    create(a,'consistency_study_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(summarize(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
