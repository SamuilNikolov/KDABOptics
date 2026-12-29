"""Recheck every repeated pose and compare actual measured delays within recording."""
import argparse
from contextlib import closing
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from . import paced_stereo_audit as audit
from .frozen_pairs import create
from .projective_budget import changes
from .refresh_summary import quantile
from .repeat_midday import manifest
from .reserve_protocol import digest,identifier

BLOCKS=('first','second')
POLICIES=('wait33','wait50','stop33','stop50')


def read(file):
    return closing(sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True))


def run(a,db,stop):
    db.executescript(audit.base.DDL+audit.EXTRA+"""
       CREATE TABLE repetition(id INTEGER PRIMARY KEY REFERENCES runs,block TEXT,
       within_pair INTEGER,registration TEXT);
    """)
    spec=manifest(a.prior)
    tag=identifier(spec)
    if (identifier(json.loads((a.campaign/'manifest.json').read_bytes()))!=tag or
            spec['original']['parent']!=digest(a.source)):
        raise ValueError('different studies')
    db.execute("INSERT INTO meta VALUES ('plan',?)",(json.dumps(spec),))
    with read(a.source) as source:
        db.executemany("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)",
                        source.execute("SELECT * FROM sources WHERE sky='high-noon'"))
        for j,(block,cell,cap) in enumerate(spec['plan'],1):
            stop()
            audit.trial(a,db,source,j,tag,cell,cap)
            idx=db.execute('SELECT id FROM runs WHERE job=?',(j,)).fetchone()[0]
            # Mode distinguishes repeats in the parent schema. Registration stays the same.
            db.execute('UPDATE schedules SET mode=? WHERE id=?',(BLOCKS[block],idx))
            db.execute('INSERT INTO repetition VALUES (?,?,?,?)',
                       (idx,BLOCKS[block],1+(j-1)%2,'similarity'))
            db.commit()
            print('Checked',j,'of 20',flush=True)
    for table,n in [('frames',9600),('wall',9600),('optical',2620),('draws',46080),('queries',23580)]:
        if db.execute('SELECT count(*) FROM '+table).fetchone()[0]!=n:
            raise ValueError('unexpected total for '+table)


def exposure(a,b):
    if not a or a.keys()!=b.keys():
        raise ValueError('unpaired frames')
    def age(x):
        return 1000*(x['finish_s']-x['slot']/30.)
    out={'frames':len(a)}
    for name,rows in [('one',a),('two',b)]:
        values=[age(r) for r in rows.values()]
        out[name+'_changed']=sum(bool(r['changed_a'] or r['changed_b']) for r in rows.values())
        out[name+'_p50_ms']=quantile(values,.5)
        out[name+'_p95_ms']=quantile(values,.95)
        out[name+'_p99_ms']=quantile(values,.99)
        out[name+'_peak_ms']=quantile(values,1.)
    out['median_delta_ms']=quantile([age(b[k])-age(a[k]) for k in a],.5)
    for label,limit in [('33',1000/30),('50',50.),('100',100.)]:
        left={k for k,x in a.items() if age(x)>limit}
        right={k for k,x in b.items() if age(x)>limit}
        out.update({k+label:v for k,v in [('one_late',len(left)),('two_late',len(right)),
                     ('added',len(right-left)),('saved',len(left-right))]})
    return out


def rows(db,phase):
    db.row_factory=sqlite3.Row
    clause="sky='high-noon'"
    args=()
    if phase!='initial':
        clause+=' AND mode=?'
        args=(phase,)
    jobs=list(db.execute('SELECT DISTINCT sha,config,queue,job FROM measured WHERE '+clause,args))
    if len(jobs)!=10:
        raise ValueError('missing timing run')
    a={(r['sha'],r['queue']):r['job'] for r in jobs}
    which={r['sha']:r['config'] for r in jobs}
    first={sha for sha in which if a[sha,'one']<a[sha,'two']}
    groups={'all':set(which),'crossing':{s for s,k in which.items() if k=='crossing'},
            'others':{s for s,k in which.items() if k!='crossing'},'one_first':first,
            'two_first':set(which)-first}
    inputs={}
    for q in ('one','two'):
        frames={(r['sha'],r['slot']):r for r in db.execute(
            'SELECT * FROM measured WHERE '+clause+' AND queue=?',(*args,q))}
        data={p:{} for p in POLICIES}
        for r in db.execute('SELECT * FROM evidence WHERE '+clause+' AND queue=?',(*args,q)):
            if r['policy'] in data:
                data[r['policy']][r['sha'],r['draw']]=r
        if len(frames)!=2400 or any(len(x)!=1280 for x in data.values()):
            raise ValueError('incomplete schedule')
        inputs[q]=frames,data
    for name,ids in groups.items():
        def sub(data):
            return {k:r for k,r in data.items() if k[0] in ids}
        out=dict(phase=phase,subset=name,recordings=len(ids),one_first=len(ids&first))
        out.update(exposure(sub(inputs['one'][0]),sub(inputs['two'][0])))
        for policy in POLICIES:
            a,b=(sub(inputs[q][1][policy]) for q in ('one','two'))
            calls=changes(b,a)
            out[policy+'_one']=calls['paired']+calls['lost']
            out[policy+'_two']=calls['available']
            for metric in ('paired','lost','gained','false','added_false','lost_false'):
                out[policy+'_'+metric]=calls[metric]
        yield out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','prior','traces','campaign','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh outputs required')
    names=('midday_audit','repeat_midday','paced_stereo','paced_stereo_audit','projective_delivery',
           'projective_budget','stereo_stages','refresh_summary','queue_deadlines','moving_audit',
           'analysis_export','persistent_trials','absolute_gap','live_group_audit','frozen_pairs')
    files={k:Path(__file__).with_name(k+'.py') for k in names}
    files.update(source=a.source,prior=a.prior,manifest=a.campaign/'manifest.json',
                 flight=Path(__file__).resolve().parents[1]/'flight.py')
    create(a,'midday_audit_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.prior) as prior,read(a.output) as db:
        result=[*rows(prior,'initial'),*rows(db,'first'),*rows(db,'second')]
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(result[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(result)
    with proof.open('x') as f:
        json.dump(dict(version=1,study=digest(a.output),prior=digest(a.prior),csv=digest(a.csv)),f)


if __name__=='__main__':
    main()
