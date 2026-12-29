"""Compare matched KDAB zoom replays with all outcomes, including wrong associations."""
import argparse
import csv
from datetime import datetime,timezone
import json
from math import ceil
from pathlib import Path
import sqlite3
from statistics import mean

from .field_scale import digest

MODES=('trim','reported','blind','stale','center')
RULES=('locked','replace','guard')
SKIES=('cold-front','high-noon','sunset')


def average(xs):
    return round(mean(xs),6) if xs else None


def quantile(xs,p):
    return round(sorted(xs)[ceil(p*len(xs))-1],6) if xs else None


def metrics(db,mode,rule,sky,table,field,n):
    rows=db.execute(f"""SELECT r.*,s.sky FROM {table} r JOIN sources s USING(sha)
                   JOIN methods USING(mode) WHERE registration=? AND policy=? AND (?='all' OR sky=?)
                   ORDER BY sha,{field}""",(mode,rule,sky,sky))
    by={(r['sha'],r[field]):r for r in rows}
    if len(by)!=n*(15 if sky=='all' else 5):
        raise ValueError('missing observations')
    return by


def deltas(out,a,b,ok):
    if a.keys()!=b.keys():
        raise ValueError('unpaired controls')
    valid={k for k,row in a.items() if ok(row)}
    base={k for k,row in b.items() if ok(row)}
    out.update(scheduled=len(a),available=len(valid),paired=len(valid&base),
               lost=len(base-valid),gained=len(valid-base))
    return sorted(valid),sorted(valid&base)


def positions(out,a,b):
    keys,shared=deltas(out,a,b,lambda r:r['status']=='supported')
    rows=[a[k] for k in keys]
    out.update(missing=sum(r['status']=='missing' for r in a.values()),
               unsupported=sum(r['status']=='unsupported' for r in a.values()),
               hold=sum(6<=r['t_s']<10 for r in rows),after=sum(13<=r['t_s'] for r in rows),
               far=sum(abs(r['along_m'])>=20 for r in rows),
               gained_far=sum(abs(a[k]['along_m'])>=20 and b[k]['status']!='supported' for k in keys))
    for metric in ('along_m','vertical_m','speed_mps'):
        values=[abs(r[metric]) for r in rows]
        out['mae_'+metric]=average(values)
        out['p95_'+metric]=quantile(values,.95)
        out['paired_mae_'+metric]=average([abs(a[k][metric]) for k in shared])
        out['ref_mae_'+metric]=average([abs(b[k][metric]) for k in shared])
    return out


def radio(out,a,b):
    keys,shared=deltas(out,a,b,lambda r:r['low_m'] is not None)
    rows=[a[k] for k in keys]
    def err(r):
        return abs(.5*(r['low_m']+r['high_m']))
    out.update(missing=len(a)-len(keys),
               outside_support=sum(r['support_code']=='unsupported' for r in rows),
               unresolved=sum(r['control']=='unresolved' for r in rows),
               false=sum(r['control'] in ('ahead','behind') for r in rows),
               minus25=sum(r['high_m']-25<=-20 for r in rows),
               plus25=sum(r['low_m']+25>=20 for r in rows),
               minus40=sum(r['minus40']=='behind' for r in rows),
               plus40=sum(r['plus40']=='ahead' for r in rows),
               mae_m=average(list(map(err,rows))),
               paired_mae_m=average([err(a[k]) for k in shared]),
               ref_mae_m=average([err(b[k]) for k in shared]))
    return out


def calibration(db,sky):
    records=list(db.execute("""SELECT r.*,c.scale,c.registration_s,c.status FROM slots r
        JOIN sources USING(sha) LEFT JOIN calibration c USING(sha,slot)
        WHERE mode='center' AND (?='all' OR sky=?)""",(sky,sky)))
    if len(records)!=(15 if sky=='all' else 5)*480:
        raise ValueError('incomplete frames')
    for phase,lo,hi in [('all',0,480),('increase',90,180),('hold',180,300),
                        ('decrease',300,390),('before',0,90),('after',390,480)]:
        block=[r for r in records if lo<=r['slot']<hi]
        fits=[r for r in block if r['scale'] is not None]
        errors=[abs(r['scale']-r['zoom'])*1e6 for r in fits]
        total=[r['total_b_s']*1000 for r in block if r['available']]
        reg=[r['registration_s']*1000 for r in block if r['status'] is not None]
        yield dict(sky=sky,phase=phase,scheduled=len(block),no_image=len(block)-len(reg),
                    estimated=len(errors),ready=len(total),mean_abs_scale_x1e6=average(errors),
                    p95_abs_scale_x1e6=quantile(errors,.95),max_abs_scale_x1e6=quantile(errors,1.),
                    p50_fit_ms=quantile(reg,.50),p95_fit_ms=quantile(reg,.95),
                    p50_b_ms=quantile(total,.50),p95_b_ms=quantile(total,.95),
                    over_30hz=sum(x>1000/30 for x in total))


def polls(db,mode):
    for slot in range(195,436,15):
        rows=list(db.execute('SELECT * FROM polls WHERE mode=? AND slot=?',(mode,slot)))
        if len(rows)>15:
            raise ValueError('duplicate windows')
        fields=('available_pairs','both_detected','first_present','second_present','locked_matches',
                'possible_matches')
        report=dict(mode=mode,end_slot=slot,designated=len(rows),planned=60*len(rows))
        report.update({k:sum(r[k] for r in rows) for k in fields})
        report['new_b']=sum(r['candidate_id'] is not None and r['candidate_id']!=r['initial_id']
                            for r in rows)
        report['new_fit']=sum(r['reason']=='fit' and r['candidate_id']!=r['initial_id'] for r in rows)
        for key in RULES[1:]:
            report[key+'_switches']=db.execute("""SELECT count(*) FROM decisions JOIN methods USING(mode)
                WHERE registration=? AND policy=? AND slot=? AND reason='replace'""",(mode,key,slot)).fetchone()[0]
        yield report


def summarize(db):
    db.row_factory=sqlite3.Row
    study=json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])
    if study not in ('refresh_audit_v1','refresh_archive_v1'):
        raise ValueError('unexpected input')
    full=study=='refresh_audit_v1'
    modes=MODES if full else MODES[:-1]
    tables=dict(refresh_positions=[],refresh_radio=[],
                refresh_windows=[row for mode in modes for row in polls(db,mode)])
    if full:
        tables['refresh_scale']=[row for sky in ('all',*SKIES) for row in calibration(db,sky)]
    for sky in ('all',*SKIES):
        for report,fn,table,field,n in [('positions',positions,'states','tick',131),
                                         ('radio',radio,'emitted','draw',256)]:
            ideal=metrics(db,'reported','locked',sky,table,field,n)
            for m in modes:
                base=metrics(db,m,'locked',sky,table,field,n)
                for rule in RULES:
                    a=base if rule=='locked' else metrics(db,m,rule,sky,table,field,n)
                    ref=ideal if rule=='locked' else base
                    out=dict(sky=sky,mode=m,policy=rule,reference='reported' if rule=='locked' else m)
                    tables['refresh_'+report].append(fn(out,a,ref))
    return tables


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    if a.output.exists():
        p.error('fresh output directory required')
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        tables=summarize(db)
    finally:
        db.close()
    a.output.mkdir()
    files={}
    for name,rows in tables.items():
        path=a.output/(name+'.csv')
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        files[name]=digest(path)
    with (a.output/'refresh.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
                       utc=datetime.now(timezone.utc).isoformat(),tables=files),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
