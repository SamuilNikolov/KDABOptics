"""Measure availability and tails at common query times on matched admissions."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path

from .admit_stereo import RATES,admit
from .field_scale import digest
from .midday_audit import read
from .projective_budget import queries,changes
from .refresh_summary import quantile
from .stereo_stages import RULES


def longest(rows):
    n=worst=0
    for r in rows:
        n=0 if r['status']=='supported' else n+1
        worst=max(worst,n)
    return worst


def timing(frames,ref):
    if not frames or not frames.keys()<=ref.keys():
        raise ValueError('missing control frames')
    def ms(r):
        return 1000*(r['finish_s']-r['slot']/30.)
    slots=[k for k in ref if k[1]%3==0 and 45<=k[1]<=435]
    if set(slots)-frames.keys():
        raise ValueError('missing scheduled query')
    age=[ms(frames[k]) for k in slots]
    prior=[ms(ref[k]) for k in slots]
    return dict(exposures=len(ref),admitted=len(frames),skipped=len(ref)-len(frames),
        changed=sum(bool(r['changed_a'] or r['changed_b']) for r in frames.values()),
        p95_admitted_ms=quantile([ms(r) for r in frames.values()],.95),
        query_count=len(slots),p95_query_ms=quantile(age,.95),
        prior_p95_query_ms=quantile(prior,.95),query_late50=sum(t>50. for t in age),
        saved50=sum(x<=50.<y for x,y in zip(age,prior)),
        added50=sum(y<=50.<x for x,y in zip(age,prior)))


def collect(db):
    import sqlite3
    db.row_factory=sqlite3.Row
    study=json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])
    if study not in ('admit_audit_v1','weather_admission_audit_v1'):
        raise ValueError('different protocol')
    weather=study=='weather_admission_audit_v1'
    for sky in ('cold-front','sunset') if weather else ('high-noon',):
        yield from collect_sky(db,sky,weather)


def collect_sky(db,sky,weather):
    configs={r['sha']:r['config'] for r in db.execute('SELECT * FROM sources WHERE sky=?',(sky,))}
    if len(configs)!=5 or len(set(configs.values()))!=5:
        raise ValueError('five distinct recording configurations required')
    for block in (0,1):
        frames,points,histories={},{},{}
        for hz in RATES:
            args=('block'+str(block),'hz'+str(hz),sky)
            def rows(view):
                return db.execute('SELECT * FROM '+view+' WHERE mode=? AND queue=? AND sky=?',args)
            frames[hz]={(r['sha'],r['slot']):r for r in rows('measured')}
            if set(frames[hz])!={k for k in frames[30] if admit(k[1],hz)}:
                raise ValueError('exposures disagree with input rate')
            for view,field,dest,count in [('positions','tick',points,131),('evidence','draw',histories,256)]:
                for policy in RULES:
                    dest[hz,policy]={}
                for r in rows(view):
                    dest[hz,r['policy']][r['sha'],r[field]]=r
                if any(len(dest[hz,policy])!=5*count for policy in RULES):
                    raise ValueError('missing observations')
        selections={'all':set(configs),
                    'others':{k for k,v in configs.items() if v!='crossing'},
                    'without_twin62':{k for k,v in configs.items() if v!='twin62'}}
        selections.update({v:{k} for k,v in configs.items()})
        for subset,labels in selections.items():
            def pick(x):
                return {k:r for k,r in x.items() if k[0] in labels}
            for hz in RATES:
                clock=timing(pick(frames[hz]),pick(frames[30]))
                if weather:
                    clock.update(sky=sky,no_image=480*len(labels)-clock['exposures'],
                                 no_query_image=131*len(labels)-clock['query_count'])
                elif clock['query_count']!=131*len(labels) or clock['admitted']!=16*hz*len(labels):
                    raise ValueError('invalid grid')
                for policy in RULES:
                    a=pick(points[hz,policy])
                    state=queries(a,pick(points[30,policy]))
                    for k in ('along_m','vertical_m','speed_mps'):
                        state['control_'+k]=state.pop('offline_'+k)
                    gap=max(longest(a[key,j] for j in range(131)) for key in labels)
                    missed=sum(r['status']=='failed_fit' for r in a.values())
                    short=sum(r['status']=='short_run' for r in a.values())
                    radio=changes(pick(histories[hz,policy]),pick(histories[30,policy]))
                    yield dict(block=block,subset=subset,hz=hz,policy=policy,
                              worst_gap_ticks=gap,failed_fit=missed,short_run=short,
                              **clock,**state,**radio)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    with read(a.source) as db:
        rows=list(collect(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code={k:digest(Path(__file__).with_name(k+'.py'))
                       for k in ('admit_report','projective_budget','refresh_summary')}),f)


if __name__=='__main__':
    main()
