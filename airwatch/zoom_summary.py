"""Keep digital zoom availability, paired pose errors and 1 Hz comparisons separate."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import json
from math import ceil
from pathlib import Path
import sqlite3
from statistics import mean

from .field_scale import digest

MODES=('trim','reported','blind','stale')
PHASES=('before','increase','hold','decrease','after')


def phase(t):
    return PHASES[sum(t>=x for x in (3,6,10,13))]


def average(rows,field):
    return round(mean(abs(r[field]) for r in rows),6) if rows else None


def sample(rows,rank):
    return round(rows[ceil(rank*len(rows))-1]*1000,4) if rows else None


def group(rows,field,valid):
    out={m:{} for m in MODES}
    for r in rows:
        key=r['sha'],r[field]
        dest=out[r['mode']]
        if key in dest:
            raise ValueError('duplicate schedule')
        dest[key]=r
    if not out['trim'] or any(x.keys()!=out['trim'].keys() for x in out.values()):
        raise ValueError('different schedules')
    support={m:{k for k,r in by.items() if valid(r)} for m,by in out.items()}
    return out,support,set.intersection(*support.values())


def optical(rows,grouping,value):
    data,usable,common=group(rows,'tick',lambda r:r['status']=='supported')
    for m,records in data.items():
        report=dict(grouping=grouping,value=value,mode=m,scheduled=len(records),
            positions=len(usable[m]),shared=len(common),paired=len(usable[m]&usable['trim']),
            gained=len(usable[m]-usable['trim']),lost=len(usable['trim']-usable[m]),
            missing=sum(r['status']=='missing' for r in records.values()),
            unsupported=sum(r['status']=='unsupported' for r in records.values()))
        for prefix,who,keys in [('own',m,usable[m]),('shared',m,common),
                                 ('paired',m,usable[m]&usable['trim']),
                                 ('baseline','trim',usable[m]&usable['trim'])]:
            selected=[data[who][k] for k in sorted(keys)]
            votes=[r for r in selected if r['vote'] is not None]
            report[prefix+'_correct']=sum(r['vote']==r['aircraft'] for r in votes)
            report[prefix+'_wrong']=sum(r['vote']!=r['aircraft'] for r in votes)
            for metric in ('along_m','horizontal_m','vertical_m','speed_mps'):
                report[prefix+'_mae_'+metric]=average(selected,metric)
        yield report


def radio(rows,grouping,value):
    data,support,common=group(rows,'draw',lambda r:r['low_m'] is not None)
    for m,records in data.items():
        out=dict(grouping=grouping,value=value,mode=m,scheduled=len(records),
                 usable=len(support[m]),shared=len(common),lost=len(support['trim']-support[m]),
                 gained=len(support[m]-support['trim']),
                 missing=sum(x['control']=='missing' for x in records.values()),
                 unsupported=sum(x['control']=='unsupported' for x in records.values()))
        for prefix,keys in [('own',support[m]),('shared',common)]:
            items=[records[k] for k in sorted(keys)]
            out[prefix+'_false']=sum(x['control'] in ('ahead','behind') for x in items)
            out[prefix+'_unresolved']=sum(x['control']=='unresolved' for x in items)
            out[prefix+'_mae_m']=round(mean(abs((x['low_m']+x['high_m'])/2)
                                           for x in items),6) if items else None
            for s in (15,25,40):
                out[prefix+'_minus'+str(s)]=sum(x['high_m']-s<=-20 for x in items)
                out[prefix+'_plus'+str(s)]=sum(x['low_m']+s>=20 for x in items)
        yield out


def collect(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='zoom_audit_v1':
        raise ValueError('unexpected input')
    cells=defaultdict(list)
    for r in db.execute('SELECT * FROM sources ORDER BY sha'):
        for g,v in [('all','all'),('sky',r['sky']),('config',r['config'])]:
            cells[g,v].append(r['sha'])
    poses,decisions,costs=[],[],[]
    for (g,v),keys in sorted(cells.items()):
        def fetch(table):
            marks=','.join('?' for _ in keys)
            return list(db.execute(f'SELECT * FROM {table} WHERE sha IN ({marks})',keys))
        raw=fetch('optical')
        slots=fetch('slots')
        trials=fetch('radio')
        if (len(raw),len(slots),len(trials))!=tuple(len(MODES)*len(keys)*n for n in (131,480,256)):
            raise ValueError('incomplete input')
        poses.extend(optical(raw,g,v))
        if g=='all':
            for tag in PHASES:
                poses.extend(optical([r for r in raw if phase(r['t_s'])==tag],'phase',tag))
        decisions.extend(radio(trials,g,v))
        for m in MODES:
            opportunities=[r for r in slots if r['mode']==m]
            valid=[r for r in opportunities if r['available']]
            elapsed=sorted(x['total_b_s'] for x in valid if x['total_b_s'] is not None)
            costs.append(dict(grouping=g,value=v,mode=m,recordings=len(keys),scheduled=len(opportunities),
                no_image=sum(r['reason']=='no_image' for r in opportunities),
                unregistered=sum(r['reason']=='unregistered' for r in opportunities),ready=len(valid),
                measured=len(elapsed),p50_b_ms=sample(elapsed,.5),p95_b_ms=sample(elapsed,.95),
                over_30hz=sum(t>1/30 for t in elapsed)))
    return dict(zoom_optical=poses,zoom_radio=decisions,zoom_service=costs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    a=p.parse_args()
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        out=collect(db)
    finally:
        db.close()
    files={key:a.folder/(key+'.csv') for key in out}
    if [len(x) for x in out.values()]!=[56,36,36] or any(f.exists() for f in files.values()):
        raise ValueError('unexpected grid or existing files')
    with (a.folder/'zoom.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
                  created=datetime.now(timezone.utc).isoformat()),f)
    for name,rows in out.items():
        with files[name].open('x',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    print('Verified',sum(map(len,out.values())),'summaries')


if __name__=='__main__':
    main()
