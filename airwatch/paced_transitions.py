"""Score the same view, repeat, target time and draw under different worker policies."""
import argparse
import csv
import json
from itertools import combinations
from pathlib import Path
import sqlite3
from statistics import mean

from .check_paced import MODES,POLICIES


def matched(a,b):
    if a.keys()!=b.keys():
        raise ValueError('mismatched schedules')
    return [(a[k],b[k]) for k in a]


def summarize(optical,comparisons):
    ok=lambda r:r['reason']=='supported'
    rows=dict(queries=len(optical),draws=len(comparisons))
    for key,group,rule in [('positions',optical,ok),
                           ('plus40',comparisons,lambda r:r['plus40']=='ahead'),
                           ('minus40',comparisons,lambda r:r['minus40']=='behind')]:
        n=sum(rule(a) and rule(b) for a,b in group)
        rows[key+'_both']=n
        rows[key+'_gained']=sum(rule(b) for _,b in group)-n
        rows[key+'_lost']=sum(rule(a) for a,_ in group)-n
    for metric in ('along_m','speed_mps','height_m'):
        for index,name in enumerate(('before','after')):
            values=[abs(pair[index][metric]) for pair in optical if all(ok(x) for x in pair)]
            rows[name+'_'+metric]=round(mean(values),5) if values else None
    return rows


def rows(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM metadata WHERE key='study'").fetchone()[0])!='paced_results_v1':
        raise ValueError('wrong source')
    for policy in POLICIES:
        def index(table,key):
            by_mode={mode:{} for mode in MODES}
            for r in db.execute(f"""SELECT * FROM {table} JOIN runs ON run=id
                              WHERE policy=?""",(policy,)):
                group=by_mode[r['mode']]
                slot=(r['config'],r['block'],r['source_sha256'],r['seed_hex'],r[key])
                if slot in group:
                    raise ValueError('duplicate outcome')
                group[slot]=r
            return by_mode
        query=index('queries','tick')
        decisions=index('comparisons','draw')
        for left,right in combinations(MODES,2):
            optical=matched(query[left],query[right])
            draws=matched(decisions[left],decisions[right])
            for config in ['all',*sorted({a['config'] for a,b in optical})]:
                def subset(tuples):
                    return [pair for pair in tuples if config=='all' or pair[0]['config']==config]
                yield dict(before=left,after=right,policy=policy,config=config,
                           **summarize(subset(optical),subset(draws)))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    db=sqlite3.connect(args.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        data=list(rows(db))
    finally:
        db.close()
    with args.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    print('Verified',len(data),'paired groups')


if __name__=='__main__':
    main()
