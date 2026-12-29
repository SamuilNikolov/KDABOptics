"""Measured stereo readiness for advancing the release of the same KDAB positions."""
import json

import numpy as np

from .distinct_study import read
from .optical_cutoff import CODES,DELIVERY,MODES,match
from .pixel_clock import DRAWS,GRID,windows
from .pixel_clock_report import summary as offline_summary
from .pixel_clock_study import track
from .trial_archive import execute,inherit,meta
from .turn_study import pack,unpack

CASES=(('same','shared'),('same','known'),('late100','shared'),('late500','strict'))
DDL="""
CREATE TABLE sequences(id INTEGER,queue TEXT,finish_s BLOB,PRIMARY KEY(id,queue)) WITHOUT ROWID;
CREATE TABLE results(id INTEGER,queue TEXT,scenario TEXT,arm TEXT,delivery_ms INTEGER,mode TEXT,
 code BLOB,slot BLOB,residual BLOB,direction BLOB,
 PRIMARY KEY(id,queue,scenario,arm,delivery_ms,mode),
 FOREIGN KEY(id,queue) REFERENCES sequences) WITHOUT ROWID;
"""


def comparison(now,base,ids):
    def arrays(data):
        return {i:(np.zeros_like(code),r,u) for i,(code,r,u) in data.items()}
    report=offline_summary(arrays(now),arrays(base),ids,ids)
    report={k:v for k,v in report.items() if not k.startswith('packets_')}
    c=np.concatenate([now[i][0] for i in ids])
    report.update({'packets_'+label:int((c==k).sum()) for k,label in enumerate(CODES)})
    return report


def run(a,db,stop,rows):
    db.executescript(DDL)
    with read(a.source) as src,read(a.grid) as grid,read(a.timing) as timing:
        config=dict(cases=CASES,modes=MODES,release_ms=DELIVERY,status=CODES)
        previous=inherit(db,src,'pixel_clock_v1',config,('grid','pixel_clock','pixel_clock_report',
                                                      'pixel_clock_study','turn_study'))
        service=meta(timing)
        if (service['study']!='paced_stereo_audit_v1'
                or service['hashes']['source']!=previous['grid']['parent']['hashes']['projective']
                or timing.execute('SELECT sum(changed_a+changed_b),count(*) FROM measured').fetchone()!=(0,14338)
                or timing.execute('SELECT sum(changed) FROM optical').fetchone()!=(0,)):
            raise ValueError('different measured detections')
        db.execute("INSERT INTO meta VALUES ('service',?)",(json.dumps(service),))
        recordings=list(src.execute("SELECT id,passage,sky,source FROM takes WHERE rig='moving' ORDER BY id"))
        if len(recordings)!=15:
            raise ValueError('incomplete recordings')
        state={i:track(grid,i) for i,_,_,_ in recordings}
        for queue in ('one','two'):
            stop()
            times={}
            for i,g,sky,source in recordings:
                d=dict(timing.execute("SELECT slot,finish_s FROM measured WHERE sha=? AND queue=?",
                                      (source,queue)))
                times[i]=np.asarray([d.get(45+3*j,np.nan) for j in range(len(GRID))])
                db.execute('INSERT INTO sequences VALUES (?,?,?)',(i,queue,pack(times[i],'<f8')))
            for scenario,arm in CASES:
                base={}
                inputs={}
                for i,g,sky,source in recordings:
                    r=src.execute("""SELECT age_s,kept,reported,unit,code,residual,direction FROM measurements
                         JOIN takes USING(id) JOIN packets USING(passage,scenario)
                         JOIN clocks USING(passage,scenario,arm) JOIN passages ON passages.id=takes.passage
                         WHERE takes.id=? AND scenario=? AND arm=?""",(i,scenario,arm)).fetchone()
                    inputs[i]=(unpack(r[0],(DRAWS,12),'<f8'),unpack(r[1],(DRAWS,12),'u1').astype(bool),
                               unpack(r[2],(DRAWS,12,4),'<f8'),unpack(r[3],(DRAWS,12,2),'<f8'))
                    base[i]=(unpack(r[4],(DRAWS,12),'u1'),unpack(r[5],(DRAWS*3,4),'<f8'),
                             unpack(r[6],(DRAWS*3,2),'<f8'))
                for delivery in DELIVERY:
                    stop()
                    for mode in MODES:
                        now={}
                        for i,g,sky,source in recordings:
                            age,kept,radio,unit=inputs[i]
                            result=match(state[i],times[i],age,kept,delivery,mode)
                            used=(result.code==0)|(result.code==6)
                            panel=(result.code,windows(radio-result.value,used),windows(unit,used))
                            if delivery==500 and scenario=='same' and arm=='known':
                                for x,y in zip(panel,base[i],strict=True):
                                    if not np.array_equal(x,y,equal_nan=True):
                                        raise ValueError('old-enough control changed')
                            now[i]=panel
                            db.execute('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?)',
                                (i,queue,scenario,arm,delivery,mode,pack(result.code,'u1'),
                                 pack(result.slot,'<i2'),pack(panel[1],'<f8'),pack(panel[2],'<f8')))
                        for s in ['all',*sorted({r[2] for r in recordings})]:
                            ids=[i for i,g,sky,source in recordings if s in ('all',sky)]
                            rows.append(dict(queue=queue,scenario=scenario,arm=arm,delivery_ms=delivery,
                                             mode=mode,sky=s,**comparison(now,base,ids)))
                db.commit()
                print('Checked',queue,scenario,arm,flush=True)
    if db.execute('SELECT count(*) FROM results').fetchone()!=(2*15*len(CASES)*len(DELIVERY)*len(MODES),):
        raise ValueError('missing deadline rows')


if __name__=='__main__':
    execute(__doc__,'optical_cutoff_v1',('source','grid','timing'),
            ('pixel_clock','pixel_clock_report','pixel_clock_study','optical_cutoff',
             'optical_cutoff_study','turn_study'),run)
