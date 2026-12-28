"""Causal label persistence for already selected aircraft. No report or truth in the rule."""
import argparse
from collections import defaultdict,deque
import csv
import json
from math import isfinite
from pathlib import Path
import sqlite3

from .analysis_store import create
from .reserve_protocol import digest

# Required matching votes, evidence horizon and maximum age of the last vote.
POLICIES={'instant':(1,0.,0.),'last300':(1,.3,.3),'last700':(1,.7,.7),
          'last1500':(1,1.5,1.5),'two300':(2,.6,.3),'four300':(4,1.,.3),
          'four700':(4,1.,.7)}


def replay(stream,policy):
    """One timestamped target at a time. Start a new stream after any identity change."""
    need,horizon,limit=POLICIES[policy]
    votes=deque()
    prev=None
    for t,visible,label in stream:
        if (not isfinite(t) or (prev is not None and t<=prev)
                or (label is not None and (not isinstance(label,str) or not label.strip()))):
            raise ValueError('invalid clock or vote')
        if prev is not None and t-prev>.16:
            votes.clear()
        prev=t
        if not visible or label=='other':
            votes.clear()
            yield None,None,'unavailable' if not visible else 'veto'
            continue
        while votes and t-votes[0][0]>horizon+1.e-8:
            votes.popleft()
        if label is not None:
            if votes and votes[-1][1]!=label:
                votes.clear()
            votes.append((t,label))
        if len(votes)<need:
            yield None,None,'insufficient'
        elif t-votes[-1][0]>limit+1.e-8:
            yield None,None,'expired'
        else:
            yield votes[-1][1],t-votes[-1][0],'direct' if label is not None else 'carried'


def tracks(twin,field,reference):
    """Truth is retained for scoring and never supplied to replay."""
    for profile,series,target in twin.execute("""
       SELECT p.profile,p.pair_id,t.aircraft FROM source_pairs p JOIN takes t ON t.id=p.take_id
       ORDER BY p.profile,p.pair_id"""):
        rows=list(twin.execute("""
           SELECT tick,t_s,status,predicted_type FROM states JOIN source_pairs USING(take_id)
           WHERE profile=? AND pair_id=? ORDER BY tick""",(profile,series)))
        yield 'testbed',profile,series,target,[(i,t,s,v,None) for i,t,s,v in rows]
    clips=field.execute("SELECT count(DISTINCT clip) FROM field_measurements WHERE channel='recognition'").fetchone()[0]
    if clips!=1 or not reference:
        raise ValueError('provide one selected real approach and its family reference')
    source=[]
    for i,t,val in field.execute("""
        SELECT frame,video_s,values_json FROM field_measurements JOIN field_frames USING(clip,frame)
        WHERE channel='recognition' ORDER BY frame"""):
        row=json.loads(val)
        source.append((i,t,'field',row['raw_family_vote'],row['display_family']))
    yield 'field','family',1,reference,source


def decisions(series):
    for domain,profile,key,target,rows in series:
        for policy in [*POLICIES,*(['archived'] if domain=='field' else [])]:
            if policy=='archived':
                labels=((v,None,'archived') for _,_,_,_,v in rows)
            else:
                labels=replay(((t,s!='missing',label) for _,t,s,label,_ in rows),policy)
            for (seq,t,s,vote,_),(result,age,status) in zip(rows,labels,strict=True):
                yield (domain,profile,key,seq,t,s,target,vote,policy,result,age,status)


def aggregate(rows):
    by=defaultdict(list)
    for domain,profile,series,seq,t,s,target,vote,policy,label,age,status in rows:
        by[domain,profile,policy].append((series,seq,s,target,vote,label,age,status))
    for (domain,profile,policy),data in sorted(by.items()):
        metrics=dict(series=len({r[0] for r in data}),frames=len(data),visible=0,unaudited=0,correct=0,wrong=0,
                     withheld=0,carried=0,carried_wrong=0,age_over300=0,older_wrong=0,
                     extra_correct=0,extra_wrong=0,lost_correct=0,removed_wrong=0,
                     longest_wrong_run=0,series_wrong=0)
        wrong_series=set()
        previous=None
        run=0
        for series,seq,s,target,vote,label,age,status in sorted(data):
            if series!=previous:
                run=0
                previous=series
            visible=s in ('supported','field')
            correct=visible and label==target
            wrong=visible and label is not None and not correct
            metrics['unaudited']+=int(not visible and label is not None)
            raw_wrong=visible and vote is not None and vote not in (target,'other')
            raw_correct=visible and vote==target
            metrics['visible']+=int(visible)
            metrics['correct']+=int(correct)
            metrics['wrong']+=int(wrong)
            metrics['withheld']+=int(label is None)
            metrics['carried']+=int(status=='carried')
            metrics['carried_wrong']+=int(status=='carried' and wrong)
            older=age is not None and age>.30000001
            metrics['age_over300']+=int(older)
            metrics['older_wrong']+=int(older and wrong)
            metrics['extra_correct']+=int(correct and not raw_correct)
            metrics['extra_wrong']+=int(wrong and not raw_wrong)
            metrics['lost_correct']+=int(raw_correct and not correct)
            metrics['removed_wrong']+=int(raw_wrong and not wrong)
            if wrong:
                wrong_series.add(series)
            run=run+1 if wrong else 0
            metrics['longest_wrong_run']=max(metrics['longest_wrong_run'],run)
        metrics['series_wrong']=len(wrong_series)
        if policy=='archived':
            for field in ('carried','carried_wrong','age_over300','older_wrong'):
                metrics[field]=None
        yield dict(domain=domain,profile=profile,policy=policy,**metrics)


DDL="""CREATE TABLE votes(domain TEXT,profile TEXT,series INTEGER,seq INTEGER,t_s REAL,support TEXT,
 target TEXT,vote TEXT,policy TEXT,label TEXT,age_s REAL,status TEXT,
 PRIMARY KEY(domain,profile,series,seq,policy)) WITHOUT ROWID"""


def run(twin,field,reference,path,out):
    if path.exists() or out.exists():
        raise FileExistsError('choose fresh destinations')
    sources={k:digest(v) for k,v in [('testbed',twin),('field',field)]}
    def open_db(p):
        return sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)
    a=open_db(twin)
    try:
        b=open_db(field)
        try:
            data=list(decisions(tracks(a,b,reference)))
        finally:
            b.close()
    finally:
        a.close()
    summary=list(aggregate(data))
    with create(path,dict(study='vote_age_v1',policies=POLICIES,source_sha256=sources,
                          code_sha256=digest(Path(__file__)))) as db:
        db.execute(DDL)
        db.executemany('INSERT INTO votes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',data)
    with out.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=summary[0],lineterminator='\n')
        w.writeheader()
        w.writerows(summary)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('twin','field','database','summary'):
        p.add_argument(arg,type=Path)
    p.add_argument('--reference',required=True)
    a=p.parse_args()
    run(a.twin,a.field,a.reference,a.database,a.summary)


if __name__=='__main__':
    main()
