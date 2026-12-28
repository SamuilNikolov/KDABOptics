"""Release only aggregated optical coverage, delay, error and decision counts."""
import argparse
from collections import Counter
import csv
import json
from math import ceil
from pathlib import Path
import sqlite3


def percentile(values,p):
    """Nearest rank, no interpolation."""
    return round(sorted(values)[ceil(len(values)*p/100)-1],5) if values else None


def mean(values):
    return round(sum(values)/len(values),5) if values else None


def paired(rows,current,reference):
    wins=sum(current(row) and not reference(row) for row in rows)
    losses=sum(reference(row) and not current(row) for row in rows)
    return wins,losses


def frames(data):
    lag=[1000*r['lag_s'] for r in data if r['lag_s'] is not None]
    return dict(frames=len(data),discarded=len(data)-len(lag),
                lag_ms_p95=percentile(lag,95),lag_ms_max=percentile(lag,100),
                over100=sum(v>100. for v in lag))


def queries(data):
    reason=Counter(r['reason'] for r in data)
    ok=[r for r in data if r['reason']=='supported']
    gaps=[abs(r['along_m']) for r in ok]
    ages=[r['age_s']*1000 for r in ok]
    win,loss=paired(data,lambda r:r['reason']=='supported',lambda r:r['baseline']=='supported')
    return dict(queries=len(data),positions=len(ok),unsupported=reason['unsupported'],
                late=reason['late'],no_fix=reason['no_fix'],unprocessed=reason['unprocessed'],
                gains=win,losses=loss,predicted=sum(age>0 for age in ages),
                source_age_ms_mean=mean(ages),along_mae_m=mean(gaps),outside20=sum(x>20. for x in gaps),
                vertical_mae_m=mean([abs(r['height_m']) for r in ok]),
                speed_mae_mps=mean([abs(r['speed_mps']) for r in ok]))


def decisions(data):
    use=[r for r in data if r['control'] not in ('missing','unsupported')]
    win,loss=paired(data,lambda r:r['plus40']=='ahead',lambda r:r['baseline']=='ahead')
    return dict(draws=len(data),usable=len(use),
                missing=sum(r['control']=='missing' for r in data),
                unsupported_draws=sum(r['control']=='unsupported' for r in data),
                control_inside=sum(r['control']=='inside' for r in use),
                control_unresolved=sum(r['control']=='unresolved' for r in use),
                false_direction=sum(r['control'] in ('ahead','behind') for r in use),
                minus40_correct=sum(r['minus40']=='behind' for r in use),
                plus40_correct=sum(r['plus40']=='ahead' for r in use),
                plus40_gains=win,plus40_losses=loss)


def rows(db):
    policies=json.loads(db.execute("SELECT value FROM metadata WHERE key='policies'").fetchone()[0])
    for profile in ('bundled','guarded'):
        for subset,clause in [('all','1'),('replayed','retracked=1'),
                              ('backlog',"""take_id IN (SELECT take_id FROM frames
                                 WHERE queue='fifo' AND lag_s>.1)""")]:
            ids={r[0] for r in db.execute(f"""SELECT take_id FROM runs
                   WHERE profile=? AND queue='latest' AND {clause}""",(profile,))}
            if not ids:
                continue
            for queue in ('fifo','latest','reclocked'):
                details=frames([r for r in db.execute('SELECT * FROM frames WHERE queue=?',(queue,))
                                if r['take_id'] in ids])
                for name in sorted(policies):
                    def records(table,field,key):
                        return [r for r in db.execute(f"""
                            SELECT a.*,b.{field} AS baseline FROM {table} a
                            JOIN {table} b USING(take_id,policy,{key})
                            WHERE a.queue=? AND a.policy=? AND b.queue='fifo'""",(queue,name))
                            if r['take_id'] in ids]
                    yield dict(profile=profile,subset=subset,queue=queue,policy=name,takes=len(ids),
                               **details,**queries(records('queries','reason','tick')),
                               **decisions(records('comparisons','plus40','draw')))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        db.row_factory=sqlite3.Row
        if json.loads(db.execute("SELECT value FROM metadata WHERE key='protocol'").fetchone()[0])!='queue_deadlines_v2':
            raise ValueError('wrong study')
        result=list(rows(db))
        with a.output.open('x',newline='') as target:
            writer=csv.DictWriter(target,fieldnames=list(result[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(result)
        print('Released',len(result),'aggregate rows')
    finally:
        db.close()


if __name__=='__main__':
    main()
