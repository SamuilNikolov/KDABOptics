"""Apply receiver times from other turns to the rendered KDAB detector trajectories."""
import json
import numpy as np

from .distinct_study import read
from .pixel_clock import (ARMS,CODES,CUT,DRAWS,EXTRA,GRID,NOISE,RECEIPTS,SEED,SHIFTS,
                          corrections,noise,optical,simulate,windows)
from .pixel_clock_report import collect
from .trial_archive import execute,inherit,meta
from .turn_study import pack,unpack

DDL="""
CREATE TABLE passages(id INTEGER PRIMARY KEY,aircraft TEXT,start_s REAL,seed INTEGER,
 donors TEXT,common_s BLOB,jitter_s BLOB,kept BLOB,reading_noise_s BLOB,noise BLOB,
 UNIQUE(aircraft,start_s));
CREATE TABLE takes(id INTEGER PRIMARY KEY,passage INTEGER REFERENCES passages,
 rig TEXT,model TEXT,sky TEXT,source TEXT,overlap INTEGER);
CREATE TABLE packets(passage INTEGER REFERENCES passages,scenario TEXT,reported BLOB,unit BLOB,
 PRIMARY KEY(passage,scenario)) WITHOUT ROWID;
CREATE TABLE clocks(passage INTEGER,scenario TEXT,arm TEXT,age_s BLOB,
 PRIMARY KEY(passage,scenario,arm),FOREIGN KEY(passage,scenario) REFERENCES packets) WITHOUT ROWID;
CREATE TABLE measurements(id INTEGER REFERENCES takes,scenario TEXT,arm TEXT,
 code BLOB,residual BLOB,direction BLOB,PRIMARY KEY(id,scenario,arm)) WITHOUT ROWID;
"""


def track(db,i):
    rows=list(db.execute('''SELECT tick,slot,status,e,north,up,ve,vn,vu FROM fits
                         WHERE id=? ORDER BY tick''',(i,)))
    if [(j,s) for j,s,*_ in rows]!=[(j,45+j*3) for j in range(len(GRID))]:
        raise ValueError('different exposure grid')
    data=np.asarray([r[3:] for r in rows],float)
    if not np.array_equal(np.isfinite(data).all(1),[r[2]=='supported' for r in rows]):
        raise ValueError('fit availability changed')
    return data


def calibration(pool,actors,target):
    selected=[]
    for i,actor in actors.items():
        if actor!=target:
            continue
        record=pool.execute("""SELECT donors,ticks,status FROM calibration WHERE
                  id=? AND condition='pixel' AND method='joint' AND policy='median'""",(i,)).fetchone()
        selected.append(record)
    if len(selected)!=2 or selected[0]!=selected[1]:
        raise ValueError('unmatched held-out donor pool')
    donors,values,code=selected[0]
    groups=json.loads(donors)
    if (sorted(i for g in groups for i in g)!=sorted(i for i in actors if actors[i]!=target)
            or any(len({actors[i] for i in g})!=1 for g in groups)):
        raise ValueError('target in calibration or repeated donor')
    delay=np.where(unpack(code,(DRAWS,),'u1')==0,unpack(values,(DRAWS,),'<f8')*.1,np.nan)
    return donors,delay


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.grid) as grid,read(a.vectors) as truth,read(a.pool) as pool,read(a.turns) as turns:
        settings=dict(arms=ARMS,extra_s=EXTRA,codes=CODES,grid=GRID.tolist(),
                      receipts_s=RECEIPTS.tolist(),draws=DRAWS,shifts_m=SHIFTS,cut_m=CUT,
                      loss=.15,jitter_s=.05,missing=.4,reading_s=.05,noise=NOISE,rho=.9**5,
                      common_s=.5,transfer=['pixel','joint','median'],seed=SEED)
        inherit(db,pool,'lag_pool_v1',settings,('turns','lag_pool_study','turn_study'))
        archive,own=meta(grid),meta(db)['hashes']
        if (archive['study']!='grid_fit_v1' or archive['hashes']['vectors']!=own['vectors']
                or archive['hashes']['grid_fit_study']!=own['grid_fit_study']):
            raise ValueError('different optical states or trajectory truth')
        db.execute('INSERT INTO meta VALUES (?,?)',('grid',json.dumps(archive)))
        actors=dict(turns.execute('SELECT id,aircraft FROM turns'))
        groups=list(grid.execute('SELECT DISTINCT aircraft,start_s FROM takes ORDER BY aircraft,start_s'))
        if len(groups)!=9:
            raise ValueError('different passages')
        for passage,(actor,start) in enumerate(groups,1):
            stop()
            donor,delay=calibration(pool,actors,actor)
            draws=noise(passage)
            db.execute('INSERT INTO passages VALUES (?,?,?,?,?,?,?,?,?,?)',
                (passage,actor,start,SEED+passage,donor,pack(delay,'<f8'),pack(draws.jitter,'<f8'),
                 pack(draws.retained,'u1'),pack(draws.reading_error,'<f8'),pack(draws.noise,'<f8')))
            records=list(grid.execute("""SELECT id,config,rig,profile,sky,source,overlap FROM takes
                  WHERE aircraft=? AND start_s=? ORDER BY id""",(actor,start)))
            target=None
            for config in sorted({r[1] for r in records}):
                raw=truth.execute("""SELECT t_s,e,north,up,ve,vn,vu FROM targets
                    WHERE config=? ORDER BY tick""",(config,))
                values=np.asarray(raw.fetchall())
                np.testing.assert_allclose(values[:,0],GRID,rtol=0.,atol=1.e-8)
                if target is not None:
                    np.testing.assert_allclose(values[:,1:],target,rtol=0.,atol=1.e-8)
                target=values[:,1:]
            for i,config,*rest in records:
                db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?)',(i,passage,*rest))
            for case,age in EXTRA.items():
                stop()
                radio,unit=simulate(target,draws,age)
                db.execute('INSERT INTO packets VALUES (?,?,?,?)',
                           (passage,case,pack(radio,'<f8'),pack(unit,'<f8')))
                times=corrections(delay,age+draws.reading_error)
                times['known']=np.full_like(draws.jitter,.5+age)
                for arm,correction in times.items():
                    db.execute('INSERT INTO clocks VALUES (?,?,?,?)',
                               (passage,case,arm,pack(correction,'<f8')))
                for i,*_ in records:
                    state=track(grid,i)
                    for arm,correction in times.items():
                        image,code=optical(state,correction,draws.retained)
                        use=code==0
                        residual=windows(radio-image,use)
                        direction=windows(unit,use)
                        db.execute('INSERT INTO measurements VALUES (?,?,?,?,?,?)',
                            (i,case,arm,pack(code,'u1'),pack(residual,'<f8'),pack(direction,'<f8')))
            db.commit()
            print('Checked geometry',passage,flush=True)
    if db.execute('SELECT count(*) FROM measurements').fetchone()!=(125*len(EXTRA)*len(ARMS),):
        raise ValueError('incomplete panel')
    rows.extend(collect(db,stop))


if __name__=='__main__':
    execute(__doc__,'pixel_clock_v1',('grid','vectors','pool','turns'),
            ('grid_fit_study','lag_pool_study','pixel_clock','pixel_clock_report',
             'pixel_clock_study','turn_study'),run)
