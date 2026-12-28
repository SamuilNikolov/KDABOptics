"""Summarize fixed, trimmed and registered views over common optical and radio schedules."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import sqlite3
from statistics import mean

MODES=('fixed','trim','registered')


def align(groups):
    """No zero fill for absent modes, missing exposures or unpaired draws."""
    if set(groups)!=set(MODES):
        raise ValueError('missing arm')
    if any(groups[key].keys()!=groups['fixed'].keys() for key in MODES):
        raise ValueError('input schedules differ')
    return {k for k in groups['fixed'] if all(groups[m][k]['status']=='supported' for m in MODES)}


def average(group,field):
    return round(mean(abs(r[field]) for r in group),5) if group else None


def collect(db):
    db.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM metadata')}
    if meta['study']!='camera_controls_v1':
        raise ValueError('wrong database')
    base=list(db.execute('SELECT * FROM sources'))
    if len(base)!=(2 if meta['pilot'] else 55):
        raise ValueError('incomplete controls')
    groups=defaultdict(set)
    for item in base:
        groups['all','all'].add(item['sha'])
        for key in ('aircraft','sky','config'):
            groups[key,item[key]].add(item['sha'])
    for (group,value),keys in sorted(groups.items()):
        def rows(table):
            fields=','.join('?' for k in keys)
            return list(db.execute(f'SELECT * FROM {table} WHERE sha IN ({fields})',tuple(keys)))
        raw=rows('runs')
        states=rows('optical')
        radio=rows('radio')
        for schedule in ('all','primary'):
            by_mode={m:{(r['sha'],r['tick']):r for r in states if r['mode']==m and
                               (schedule=='all' or 15<=r['tick']<=125 and r['tick']%10==5)} for m in MODES}
            common=align(by_mode)
            for mode in MODES:
                samples=list(by_mode[mode].values())
                supported=[r for r in samples if r['status']=='supported']
                matched=[by_mode[mode][k] for k in common]
                draws=[r for r in radio if r['mode']==mode]
                recordings=[r for r in raw if r['mode']==mode]
                if (len(samples)!=len(keys)*(131 if schedule=='all' else 12)
                        or len(draws)!=len(keys)*256 or len(recordings)!=len(keys)):
                    raise ValueError('incorrect group size')
                out=dict(schedule=schedule,grouping=group,value=value,mode=mode,
                         recordings=len(keys),frames=sum(r['frames'] for r in recordings),
                         b_available=sum(r['available'] for r in recordings),
                         a_changed=sum(r['a_changed'] for r in recordings),scheduled=len(samples),
                         positions=len(supported),common=len(common),
                         unsupported=sum(r['status']=='unsupported' for r in samples),
                         missing=sum(r['status']=='missing' for r in samples))
                for name,items in [('own',supported),('matched',matched)]:
                    for label in ('a_vote','b_vote','vote'):
                        issued=[r for r in items if r[label] is not None]
                        correct=sum(r[label]==r['aircraft'] for r in issued)
                        out[name+'_'+label+'_correct']=correct
                        out[name+'_'+label+'_wrong']=len(issued)-correct
                    for metric in ('along_m','vertical_m','speed_mps'):
                        out[name+'_mae_'+metric]=average(items,metric)
                out.update(draws=len(draws),usable=sum(r['control'] not in ('missing','unsupported') for r in draws),
                           false_direction=sum(r['control'] in ('ahead','behind') for r in draws),
                           minus40=sum(r['minus40']=='behind' for r in draws),
                           plus40=sum(r['plus40']=='ahead' for r in draws))
                yield out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        data=list(collect(db))
    finally:
        db.close()
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    print('Verified',len(data),'control summaries')


if __name__=='__main__':
    main()
