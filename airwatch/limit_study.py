"""Bounded source ages on the matched ramp and step epochs, without timing truth in decisions."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import zlib

import numpy as np

from .anchor_comparison import write
from .delay_limits import CAPS_MS, decide, limits, residual
from .distinct_study import read
from .drift import AGES_MS, measure, ramps
from .drift_study import input_data, pack, report_position, unpack
from .field_scale import digest
from .frozen_pairs import create
from .path_fallback import vote
from .rolling_evidence import CHANGE, N, WINDOW, decode, marks

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,offset_s REAL,
 burst_u REAL,kept TEXT,clustered TEXT,PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE treatments(arm INTEGER PRIMARY KEY,hidden_ms INTEGER,clock TEXT,policy TEXT,
 cap_ms INTEGER,UNIQUE(hidden_ms,clock,policy,cap_ms));
CREATE TABLE bounds(arm INTEGER REFERENCES treatments,id INTEGER REFERENCES takes,
 interval BLOB,conflict BLOB,reset BLOB,PRIMARY KEY(arm,id)) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,arm INTEGER REFERENCES treatments,kind TEXT,
 plateau_m INTEGER,delta_m TEXT,UNIQUE(arm,kind,plateau_m));
CREATE TABLE traces(test INTEGER REFERENCES tests,id INTEGER REFERENCES takes,packet BLOB,
 confirmed BLOB,PRIMARY KEY(test,id)) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM traces JOIN tests USING(test)
 JOIN treatments USING(arm) JOIN takes USING(id);
"""


def arms():
    for cap in CAPS_MS:
        yield 'primary','range',cap
    for clock in ('sparse','shared'):
        yield clock,'open',1000
        for cap in CAPS_MS:
            yield clock,'strict',cap
            yield clock,'release',cap


def offsets():
    yield 'control',0,np.zeros(N)
    for rate,limit,delta in ramps(CHANGE):
        if rate==10:
            yield 'ramp',int(limit),delta
            yield 'step',int(limit),limit*(np.arange(N)>=CHANGE)


def batches(takes):
    for i, row in enumerate(takes):
        yield row[0],slice(256*i,256*(i+1))


def bound_rows(takes,arm,interval,age):
    for key,s in batches(takes):
        values=zlib.compress(interval[s].astype('<f8').tobytes(),1)
        yield arm,key,values,np.packbits(age.conflict[s]).tobytes(),np.packbits(age.reset[s]).tobytes()


def describe(interval, age):
    late=interval[:,CHANGE:]
    lo,hi=late[:,:,0],late[:,:,1]
    used=np.isfinite(lo)
    error=np.abs((lo[used]+hi[used])*.5)
    return dict(usable=int(used.sum()),conflict_packets=int(age.conflict[:,CHANGE:].sum()),
                conflict_histories=int(age.conflict.any(1).sum()),
                contains_shift=int(((lo<=0)&(hi>=0)).sum()),
                width_m=round(float((hi-lo)[used].mean()),5),
                midpoint_mae_m=round(float(error.mean()),5),
                midpoint_p95_m=round(float(np.quantile(error,.95)),5))


def compare_frozen(ref, controls, takes, ms, clock, kind, plateau, packet, final):
    if kind=='step':
        if ms!=500:
            return
        event='inside' if abs(plateau)==15 else 'onset'
        rows=list(controls.execute("""SELECT id,draw,packet_vote,two_of_three FROM results
              WHERE clock=? AND event=? AND shift_m=? ORDER BY id,draw""",(clock,event,plateau)))
        if [r[:2] for r in rows]!=[(k[0],d) for k in takes for d in range(256)]:
            raise ValueError('unpaired control histories')
        for i,current in enumerate((packet,final),2):
            np.testing.assert_array_equal(decode([r[i] for r in rows]),current)
    else:
        query=ref.execute("""SELECT id,packet,two_of_three FROM results WHERE clock=?
            AND loss='random' AND start_j=? AND hidden_ms=? AND rate_m_per_step=?
            AND plateau_m=? ORDER BY id""",(clock,CHANGE,ms,10 if kind=='ramp' else 0,plateau))
        for (i,p,q),(key,s) in zip(query,batches(takes),strict=True):
            if i!=key:
                raise ValueError('unmatched ramp')
            np.testing.assert_array_equal(unpack(p),packet[s])
            np.testing.assert_array_equal(unpack(q),final[s])


def replay(a, db, stop, out):
    db.executescript(DDL)
    with read(a.source) as src, read(a.controls) as controls, read(a.ramps) as ref:
        def meta(d):
            return {k:json.loads(v) for k,v in d.execute('SELECT * FROM meta')}
        parent,prior,own=meta(src),meta(ref),meta(db)['hashes']
        if (parent['study']!='rolling_study_v1' or prior['study']!='drift_study_v1'
                or meta(controls)['study']!='distinct_reports_v1'
                or any(own[k]!=prior['hashes'][k] for k in ('source','controls','flight','drift_study',
                       'drift','rolling_evidence','distinct_reports','path_fallback','transition_clock',
                       'pixel_audit','moving_audit'))):
            raise ValueError('incompatible clocks, trajectories or reference')
        protocol=dict(ages_ms=AGES_MS,arms=list(arms()),start=CHANGE,loss='random',
                      raw_interval='zlib float64 little endian [256,13,2]',
                      bits='packbits big [256,13]',actions='zlib int8 [256,9]')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                        ('settings',json.dumps(protocol))])
        takes,x,patterns=input_data(db,src)
        kept=patterns['random']
        available=kept & x['eligible']
        axis=np.array(parent['settings']['axis'])
        for ms in AGES_MS:
            stop()
            extra=np.broadcast_to((np.arange(N)>=CHANGE)*(ms/1000.),kept.shape)
            report=report_position(takes,x,extra,axis)
            if ms==500:
                np.testing.assert_allclose(report,x['reported'],rtol=0.,atol=1.e-8)
            for clock,policy,cap in arms():
                stop()
                tag=marks(x['base'],extra,x['aux'],x['missing'],x['primary'],clock)
                age=limits(x['primary'],tag,kept,cap,policy)
                if ms<=cap and age.conflict.any():
                    raise ValueError('unexpected timing conflict within cap')
                interval=residual(report,x['station'],x['frame'],x['speed'],available,age)
                params=dict(hidden_ms=ms,clock=clock,policy=policy,cap_ms=cap)
                arm=db.execute('INSERT INTO treatments VALUES (NULL,?,?,?,?)',
                               tuple(params.values())).lastrowid
                db.executemany('INSERT INTO bounds VALUES (?,?,?,?,?)',bound_rows(takes,arm,interval,age))
                metrics=describe(interval,age)
                for kind,plateau,delta in offsets():
                    packet=vote(interval,delta)
                    final=decide(packet,age.reset)
                    if policy=='open' or (policy=='range' and cap==0):
                        compare_frozen(ref,controls,takes,ms,clock,kind,plateau,packet,final)
                    case=db.execute('INSERT INTO tests VALUES (NULL,?,?,?,?)',
                                    (arm,kind,plateau,json.dumps(delta.tolist()))).lastrowid
                    db.executemany('INSERT INTO traces VALUES (?,?,?,?)',
                        ((case,i,pack(packet[s]),pack(final[s])) for i,s in batches(takes)))
                    post=packet[:,CHANGE-WINDOW+1:]
                    out.append(dict(**params,kind=kind,plateau_m=plateau,**metrics,
                        unavailable=int((post==3).sum()),ambiguous=int((post==2).sum()),
                        **measure(final,x['receipt'],CHANGE,delta)))
            db.commit()
            print('Verified',ms,'ms',flush=True)
    if (len(out)!=1664 or db.execute('SELECT count(*) FROM traces').fetchone()!=(24960,)
            or db.execute('SELECT count(*) FROM bounds').fetchone()!=(1920,)):
        raise ValueError('incomplete sweep')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','controls','ramps','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,default=[],action='append')
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    files={k:getattr(a,k) for k in ('source','controls','ramps')}
    for name in ('limit_study','delay_limits','drift','drift_study','distinct_study','distinct_reports',
                 'path_fallback','rolling_evidence','transition_clock','pixel_audit','moving_audit',
                 'anchor_comparison','frozen_pairs'):
        files[name]=Path(__file__).with_name(name+'.py')
    files['flight']=Path(__file__).resolve().parents[1]/'flight.py'
    out=[]
    create(a,'limit_study_v1',files,lambda db,stop:replay(a,db,stop,out))
    write(a.csv,out)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
