"""Compact per-condition estimates on all eligible and common stereo histories."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import sqlite3

from .anchor_offsets import METHODS


def aligned(db,table,field,profile,rules):
    data=defaultdict(dict)
    for x in db.execute(f'SELECT t.* FROM {table} t JOIN takes USING(id) WHERE profile=? ORDER BY id,{field}',(profile,)):
        if x['method'] not in rules:
            continue
        key=x['id'],x[field]
        pair=data[key]
        valid=x['status']=='supported' if field=='tick' else x['low_m'] is not None
        if x['method'] in pair:
            raise ValueError('duplicate schedule')
        pair[x['method']]=valid
    if any(p.keys()!=set(rules) for p in data.values()):
        raise ValueError('missing arm')
    return {key for key,ok in data.items() if all(ok.values())}


def average(items):
    return round(sum(items)/len(items),6) if items else None


def optical(rows):
    errors=dict()
    for key in ('along_m','vertical_m','speed_mps'):
        errors[key+'_mae']=average([abs(r[key]) for r in rows])
    errors['along_bias_m']=average([r['along_m'] for r in rows])
    return errors


def radio(rows):
    m=[(r['low_m']+r['high_m'])*.5 for r in rows]
    out=dict(radio_bias_m=average(m),radio_mae_m=average(list(map(abs,m))),
             false_direction=sum(r['low_m']>=20 or r['high_m']<=-20 for r in rows),
             unresolved=sum(r['control']=='unresolved' for r in rows))
    for shift in (15,25,40):
        out['minus'+str(shift)]=sum(r['high_m']-shift<=-20. for r in rows)
        out['plus'+str(shift)]=sum(r['low_m']+shift>=20. for r in rows)
    return out


def groups(db,profile):
    for r in db.execute('SELECT * FROM takes WHERE profile=? ORDER BY id',(profile,)):
        yield (r['id'],[('all','all'),('sky',r['sky']),('aircraft',r['aircraft']),('config',r['config'])])


def summarize(db,methods=METHODS):
    db.row_factory=sqlite3.Row
    for profile in ('bundled','guarded'):
        ids=dict(groups(db,profile))
        if len(ids)!=55:
            raise ValueError('missing recordings')
        fixed=[]
        for table,field in [('epochs','tick'),('draws','draw')]:
            fixed.append(aligned(db,table,field,profile,methods))
        for method in methods:
            samples=defaultdict(list)
            histories=defaultdict(list)
            for table,by in [('optical',samples),('radio',histories)]:
                for r in db.execute(f'SELECT * FROM {table} WHERE profile=? AND method=? ORDER BY id',
                                    (profile,method)):
                    for label in ids[r['id']]:
                        by[label].append(r)
            for (kind,value),raw in sorted(samples.items()):
                draws=histories[kind,value]
                supported=[r for r in raw if r['status']=='supported']
                chosen=[r for r in supported if (r['id'],r['tick']) in fixed[0]]
                usable=[r for r in draws if r['low_m'] is not None]
                paired=[r for r in usable if (r['id'],r['draw']) in fixed[1]]
                out=dict(profile=profile,method=method,grouping=kind,value=value,
                    recordings=len({r['id'] for r in raw}),
                    passages=len({(r['seed'],r['start_s']) for r in raw}),
                    ticks=len(raw),positions=len(supported),shared_positions=len(chosen),
                    scheduled=len(draws),usable=len(usable),shared_usable=len(paired),
                    early_short=sum(r['early']<3 for r in draws),
                    late_short=sum(r['early']>=3 and r['late']<3 for r in draws),
                    unsupported=sum(r['control']=='unsupported' for r in draws))
                for prefix,opt,radio_rows in (('',supported,usable),('shared_',chosen,paired)):
                    for k,v in {**optical(opt),**radio(radio_rows)}.items():
                        out[prefix+k]=v
                yield out


def pixels(db):
    db.row_factory=sqlite3.Row
    for profile in ('bundled','guarded'):
        for method in METHODS:
            for eye in ('a','b'):
                cur=db.execute(f"""SELECT aircraft,count(*) AS observations,sum(valid) AS valid,
                  round(avg({eye}x_error),6) AS bias_x_px,round(avg({eye}y_error),6) AS bias_y_px,
                  round(avg(abs({eye}x_error)),6) AS mae_x_px,round(avg(abs({eye}y_error)),6) AS mae_y_px
                  FROM rays JOIN takes USING(id) WHERE profile=? AND method=? GROUP BY aircraft
                  ORDER BY aircraft""",(profile,method))
                for row in cur:
                    yield dict(profile=profile,method=method,eye=eye,**dict(row))


def write(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('summary',type=Path)
    p.add_argument('projection',type=Path)
    a=p.parse_args()
    if a.summary.exists() or a.projection.exists() or a.projection==a.summary:
        p.error('two new filenames required')
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(summarize(db))
        images=list(pixels(db))
    finally:
        db.close()
    if len(rows)!=308 or len(images)!=140:
        raise ValueError('incorrect study grid')
    write(a.summary,rows)
    write(a.projection,images)
    print('Wrote',len(rows),'matched results and',len(images),'projection summaries')


if __name__=='__main__':
    main()
