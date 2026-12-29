"""Registration, matched position, type and radio outcomes for camera rotation."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest
from .projective_replay import MODES
from .refresh_summary import SKIES,RULES,metrics,positions,radio,quantile


def image_metrics(db,mode,sky):
    samples=list(db.execute("""SELECT * FROM exposure WHERE mode=? AND (?='all' OR sky=?)
        ORDER BY sha,slot""",(mode,sky,sky)))
    n=15 if sky=='all' else 5
    if len(samples)!=n*480:
        raise ValueError('incomplete exposure schedule')
    report=dict(sky=sky,mode=mode,recordings=n,planned=len(samples))
    for reason in ('no_image','unregistered','crop','ready'):
        report[reason]=sum(r['reason']==reason for r in samples)
    fitted=[r for r in samples if r['holdout_px'] is not None]
    errors=[r['holdout_px'] for r in fitted]
    measured=[r for r in samples if r['total_b_s'] is not None]
    ready=[r for r in measured if r['available']]
    late=[1000*(r['finish_s']-r['slot']/30.) for r in ready]
    fit=[1000*r['registration_s'] for r in measured]
    service=[1000*r['total_b_s'] for r in ready]
    if report['planned']!=len(measured)+report['no_image'] or len(ready)!=report['ready']:
        raise ValueError('missing service times')
    report.update(fitted=len(errors),within_one=sum(x<=1 for x in errors),
        over_three=sum(x>3 for x in errors),p50_max_px=quantile(errors,.5),p95_max_px=quantile(errors,.95),
        worst_px=quantile(errors,1),p50_fit_ms=quantile(fit,.5),p95_fit_ms=quantile(fit,.95),
        p50_service_ms=quantile(service,.5),p95_service_ms=quantile(service,.95),
        service_over_frame=sum(x>1000/30 for x in service),p95_finish_ms=quantile(late,.95),
        finish_over_frame=sum(x>1000/30 for x in late),finish_over_100=sum(x>100 for x in late))
    return report


def optical(out,a,b):
    r=positions(out,a,b)
    good=[x for x in a.values() if x['status']=='supported']
    held=[x for x in good if x['vote'] is not None]
    r.update(correct=sum(x['vote']==x['aircraft'] for x in held),
             wrong=sum(x['vote']!=x['aircraft'] for x in held),abstained=len(good)-len(held))
    return r


def collect(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='projective_audit_v1':
        raise ValueError('different study')
    tables=dict(projective_frames=[],projective_positions=[],projective_radio=[])
    aircraft=dict(db.execute('SELECT sha,aircraft FROM sources'))
    for sky in ('all',*SKIES):
        for m in MODES:
            tables['projective_frames'].append(image_metrics(db,m,sky))
        for table,fn,key,num,report in [('states',optical,'tick',131,'positions'),
                                         ('emitted',radio,'draw',256,'radio')]:
            for p in RULES:
                ref=metrics(db,'oracle',p,sky,table,key,num)
                for m in ('trim',*MODES):
                    data=metrics(db,m,p,sky,table,key,num)
                    if table=='states':
                        data={k:dict(r,aircraft=aircraft[k[0]]) for k,r in data.items()}
                    out=dict(sky=sky,mode=m,policy=p)
                    tables['projective_'+report].append(fn(out,data,ref))
    return tables


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        tables=collect(db)
    a.output.mkdir()
    paths={}
    for name,rows in tables.items():
        path=a.output/(name+'.csv')
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        paths[name]=digest(path)
    with (a.output/'summary.local.json').open('x') as f:
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),artifacts=paths,
                       source=digest(a.source),code=digest(Path(__file__)),
                       metrics=digest(Path(__file__).with_name('refresh_summary.py'))),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
