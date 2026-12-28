"""Paired changes in evidence when replacing the second camera stream."""
import argparse
from collections import Counter,defaultdict
import csv
import json
from pathlib import Path
import sqlite3

from .control_report import MODES

PAIRS=(('registered','trim'),('trim','fixed'),('registered','fixed'))
TWIN={'DA42','DA62'}


def paired(db,table):
    key='tick' if table=='optical' else 'draw'
    groups=defaultdict(dict)
    for row in db.execute('SELECT * FROM '+table):
        group=groups[row['sha'],row[key]]
        if row['mode'] in group:
            raise ValueError('duplicate mode')
        group[row['mode']]=row
    for group in groups.values():
        if set(group)!=set(MODES):
            raise ValueError('missing matched mode')
        yield group


def transition(count,key,a,b):
    count[key+'_lost']+=int(a and not b)
    count[key+'_gained']+=int(b and not a)


def label(r):
    if r['vote'] is None:
        return 'silent'
    if r['vote']==r['aircraft']:
        return 'right'
    return 'swap' if {r['aircraft'],r['vote']}==TWIN else 'other'


def optical(c,a,b):
    c['scheduled']+=1
    ok=a['status']=='supported'
    new=b['status']=='supported'
    transition(c,'position',ok,new)
    c['both']+=int(ok and new)
    for key in ('right','swap','other','silent'):
        transition(c,key,ok and label(a)==key,new and label(b)==key)
    if ok and new:
        c['vote_changed']+=int(a['vote']!=b['vote'])
        c['a_vote_changed']+=int(a['a_vote']!=b['a_vote'])
        c['b_vote_changed']+=int(a['b_vote']!=b['b_vote'])
        for event in ('right','swap','other','silent'):
            c['swap_to_'+event]+=int(label(a)=='swap' and label(b)==event)


def radio(c,a,b):
    c['draws']+=1
    transition(c,'usable',a['control'] not in ('missing','unsupported'),
               b['control'] not in ('missing','unsupported'))
    for key,target in [('minus40','behind'),('plus40','ahead')]:
        transition(c,key,a[key]==target,b[key]==target)
    transition(c,'false_direction',a['control'] in ('ahead','behind'),b['control'] in ('ahead','behind'))


def collect(db):
    db.row_factory=sqlite3.Row
    info={r[0]:json.loads(r[1]) for r in db.execute('SELECT * FROM metadata')}
    if info['study']!='camera_controls_v1':
        raise ValueError('wrong source')
    output=defaultdict(Counter)
    for table in ('optical','radio'):
        for group in paired(db,table):
            r=group['fixed']
            categories=[('all','all'),('sky',r['sky']),('aircraft',r['aircraft'])]
            if r['aircraft'] in TWIN:
                categories.append(('diamonds',r['sky']))
            if r['sky']=='backlight' and r['config'] in ('twin42','twin62'):
                categories.append(('pilot','backlight'))
            for prior,later in PAIRS:
                a,b=group[prior],group[later]
                for schedule in ('all','primary'):
                    if table=='optical' and schedule=='primary' and r['t_s'] not in range(3,15):
                        continue
                    for category,value in categories:
                        c=output[schedule,category,value,prior,later]
                        (optical if table=='optical' else radio)(c,a,b)
    fields=sorted(set().union(*(c.keys() for c in output.values())))
    for key,c in sorted(output.items()):
        result=dict(zip(('schedule','grouping','value','before','after'),key,strict=True))
        result.update({k:c[k] for k in fields})
        yield result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(collect(db))
    finally:
        db.close()
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Wrote',len(rows),'paired changes')


if __name__=='__main__':
    main()
