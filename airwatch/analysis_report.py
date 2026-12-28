"""Reconcile matched testbed decisions and export grouped, identifier-free counts."""
import argparse
import csv
from pathlib import Path
import sqlite3

from .analysis_store import validate,SCHEMA
from .check_resection import read

BY_SKY="""
SELECT capture,weather,detector,method,
 count(DISTINCT take_id) AS takes,count(DISTINCT trajectory) AS paths,
 count(DISTINCT seed_hex) AS draw_streams,
 sum(onset='none') AS scheduled,
 sum((onset='none')*usable) AS supported,
 sum((onset='none')*(decision='missing')) AS missing,
 sum((onset='none')*(decision='unsupported')) AS unsupported,
 sum(false_alert) AS false_directions,
 sum((onset='none')*(decision='inside')) AS inside,
 sum((onset='none')*(decision='unresolved')) AS unresolved,
 sum((onset='full' AND shift_m=-40)*coalesce(correct_direction,0)) AS full_negative40,
 sum((onset='full' AND shift_m=40)*coalesce(correct_direction,0)) AS full_positive40,
 sum((onset='step' AND shift_m=-40)*coalesce(correct_direction,0)) AS step_negative40,
 sum((onset='step' AND shift_m=40)*coalesce(correct_direction,0)) AS step_positive40
FROM paired
GROUP BY capture,weather,detector,method ORDER BY 1,2,3,4
"""

BY_STATE="""
SELECT capture,weather,detector,count(DISTINCT take_id) AS takes,
 count(DISTINCT trajectory) AS paths,count(*) AS scheduled,
 sum(status='supported') AS supported,sum(status='missing') AS missing,
 sum(status='unsupported') AS unsupported,
 sum(status='supported' AND predicted_type IS NOT NULL) AS voted,
 sum(status='supported' AND coalesce(predicted_type=aircraft,0)) AS correct,
 sum(status='supported' AND abs(along_error_m)>20) AS outside20,
 round(avg(CASE WHEN status='supported' THEN abs(along_error_m) END),5) AS along_mae_m,
 round(avg(CASE WHEN status='supported' THEN abs(height_error_m) END),5) AS height_mae_m,
 round(avg(CASE WHEN status='supported' THEN abs(along_speed_error_mps) END),5) AS speed_mae_mps
FROM states JOIN takes ON takes.id=take_id
WHERE tick BETWEEN 15 AND 125 AND tick%10=5
GROUP BY capture,weather,detector ORDER BY 1,2,3
"""

BY_PAIR="""
WITH contrasts AS (
 SELECT p.capture,p.weather,p.detector,p.take_id,p.draw,p.method,p.shift_m,
        p.correct_direction AS hit,b.correct_direction AS prior,p.usable AND b.usable AS ok
 FROM paired p JOIN paired b
    ON b.take_id=p.take_id AND b.draw=p.draw AND b.method='unlinked'
   AND b.onset=p.onset AND b.shift_m=p.shift_m
 WHERE p.method IN ('camera','paired','withhold') AND p.onset='full'
 AND abs(p.shift_m)=40
)
SELECT capture,weather,detector,method,shift_m,count(DISTINCT CASE WHEN ok THEN take_id END) AS contributing_takes,
 sum(ok) AS matched,sum(ok AND hit AND prior) AS both_correct,sum(ok AND hit AND NOT prior) AS improved,
 sum(ok AND prior AND NOT hit) AS lost,sum(ok AND NOT hit AND NOT prior) AS neither_correct
FROM contrasts GROUP BY capture,weather,detector,method,shift_m ORDER BY 1,2,3,4,5
"""


def reconcile(db):
    """This reference check is for the frozen 20 + 29 recording cohort."""
    if db.execute('PRAGMA user_version').fetchone()!=(SCHEMA,):
        raise ValueError('unsupported schema')
    validate(db)
    radio=read('persistent_radio',['capture','camera','onset','shift_m','method'])
    guard=read('absolute_clock',['capture','case','bias_ms','policy'])
    optical=read('persistent_optics',['capture','camera'])
    rows=db.execute("""
        SELECT capture,onset,shift_m,method,count(*),sum(usable),
          sum(decision='missing'),sum(decision='unsupported'),sum(decision='ahead'),
          sum(decision='behind'),sum(decision='inside'),sum(decision='unresolved')
        FROM paired GROUP BY capture,onset,shift_m,method""").fetchall()
    if len(rows)!=98:
        raise ValueError('unexpected cohort or missing methods')
    for mode,onset,shift,method,*values in rows:
        columns=['trials','supported','missing','unsupported','ahead','behind','inside','unresolved']
        if method=='withhold':
            baseline=guard[mode,'nominal','0','withhold']
            if shift:
                if abs(shift)==40 and values[4 if shift>0 else 5]!=baseline['positive40' if shift>0 else 'negative40']:
                    raise ValueError('clock intervention drift')
                columns=columns[:4]
        else:
            baseline=radio[mode,'nominal',onset,str(shift),method]
        if any(baseline[k]!=x for k,x in zip(columns,values)):
            raise ValueError('published comparison mismatch')
    state=db.execute(BY_STATE)
    keys=[x[0] for x in state.description]
    data=[dict(zip(keys,row)) for row in state]
    for mode in ('simultaneous','registered'):
        for col in ('takes','supported','missing','unsupported','correct','voted','outside20'):
            if sum(r[col] for r in data if r['capture']==mode)!=optical[mode,'nominal'][col]:
                raise ValueError('published optical counts changed')
    return len(rows)


def export(db,prefix):
    files=[(prefix.with_name(prefix.name+'_'+suffix+'.csv'),query) for suffix,query in
           [('conditions',BY_SKY),('states',BY_STATE),('pairs',BY_PAIR)]]
    if any(p.exists() for p,_ in files):
        raise FileExistsError('choose a new prefix')
    for path,query in files:
        result=db.execute(query)
        with path.open('x',newline='') as file:
            w=csv.writer(file,lineterminator='\n')
            w.writerow([x[0] for x in result.description])
            w.writerows(result)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('--prefix',type=Path)
    a=p.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        print('Verified cohort rows',reconcile(db))
        for name in ('takes','states','observations','outcomes','field_frames','field_measurements'):
            print(name,db.execute('SELECT count(*) FROM '+name).fetchone()[0])
        if a.prefix:
            export(db,a.prefix)
    finally:
        db.close()


if __name__=='__main__':
    main()
