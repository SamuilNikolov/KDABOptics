"""Paced wall-clock ages and paired outcomes compared with the cost-only schedule."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest
from .projective_budget import changes
from .refresh_summary import SKIES,quantile
from .stage_report import matched,tails
from .stereo_stages import RULES


def exposure(data,peer,simulation,n):
    if data.keys()!=peer.keys() or data.keys()!=simulation.keys() or not data:
        raise ValueError('missing measured or modeled frame')
    age=lambda r:1000*(r['finish_s']-r['slot']/30.)
    values=list(data.values())
    delta=[age(data[k])-age(peer[k]) for k in data]
    out=dict(recordings=n,planned=n*480,processed=len(data),absent=n*480-len(data),
             registered=sum(r['registered'] for r in values),
             changed_a=sum(r['changed_a'] for r in values),changed_b=sum(r['changed_b'] for r in values))
    metrics={'admit':[1000*(r['admit_s']-r['slot']/30.) for r in values],
             'active':[1000*r['service_s'] for r in values],
             'fit':[1000*r['fit_s'] for r in values],
             'age':list(map(age,values)),'model_age':list(map(age,simulation.values())),
             'vs_one':delta}
    for k,samples in metrics.items():
        for tag,p in [('p50',.5),('p95',.95),('p99',.99)]:
            out[tag+'_'+k+'_ms']=quantile(samples,p)
    out.update(max_age_ms=quantile(metrics['age'],1.),input_late=sum(
               r['ready_s']>r['slot']/30. for r in values if r['slot']!=0))
    for tag,delay in [('33',1000/30),('50',50.),('100',100.)]:
        late={k for k,r in data.items() if age(r)>delay}
        before={k for k,r in peer.items() if age(r)>delay}
        predicted={k for k,r in simulation.items() if age(r)>delay}
        out['late'+tag]=len(late)
        out['new_late'+tag]=len(late-before)
        out['saved'+tag]=len(before-late)
        out['model_late'+tag]=len(predicted)
        out['missed_by_model'+tag]=len(late-predicted)
    return out


def collect(db,model,source):
    db.row_factory=model.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    old={k:json.loads(v) for k,v in model.execute('SELECT * FROM meta')}
    if (meta['study']!='paced_stereo_audit_v1' or old['study']!='stereo_stages_v1'
            or old['hashes']['source']!=meta['hashes']['source']
            or old['hashes']['source']!=digest(source)):
        raise ValueError('different recordings or campaign')
    schedules=[]
    outcomes=[]
    head={}
    for measured,prior in [('one','parallel'),('two','two')]:
        rows={(r['sha'],r['slot']):r for r in db.execute(
            'SELECT * FROM measured WHERE queue=? ORDER BY id,slot',(measured,))}
        expected={(r['sha'],r['slot']):r for r in model.execute(
            'SELECT sha,slot,finish_s FROM timing WHERE queue=? ORDER BY id,slot',(prior,))}
        if len(rows)!=7169:
            raise ValueError('wrong number of frames')
        q=matched(db,'positions','tick',measured)
        d=matched(db,'evidence','draw',measured)
        if measured=='one':
            head=dict(frames=rows,radio=d,positions=q)
        for sky in ('all',*SKIES):
            def subset(data):
                return {k:r for k,r in data.items() if sky=='all' or r['sky']==sky}
            n=15 if sky=='all' else 5
            frames=subset(rows)
            if len({k[0] for k in frames})!=n:
                raise ValueError('recordings missing from sky')
            simulation={k:expected[k] for k in frames}
            costs=exposure(frames,subset(head['frames']),simulation,n)
            stats=db.execute("""SELECT sum(changed),sum(status='supported' AND vote IS NOT NULL AND vote!=aircraft),
                sum(status='supported' AND vote IS NOT NULL AND vote=aircraft),sum(status='supported' AND vote IS NULL)
                FROM optical JOIN schedules USING(id) JOIN sources USING(sha)
                WHERE queue=? AND (?='all' OR sky=?)""",(measured,sky,sky)).fetchone()
            schedules.append(dict(queue=measured,sky=sky,**costs,changed_states=stats[0],
                    wrong=stats[1],correct=stats[2],abstained=stats[3]))
            for rule in RULES:
                data=subset(d[rule])
                pos=subset(q[rule])
                raw=tails(pos,subset(q['offline']))
                calls=changes(data,subset(d['offline']))
                pair=changes(data,subset(head['radio'][rule]))
                ticks=tails(pos,subset(head['positions'][rule]))
                effects={'vs_one_'+k:pair[k] for k in ('paired','lost','gained','added_minus25','lost_minus25',
                       'added_plus25','lost_plus25','added_false','lost_false','paired_mae_m','ref_mae_m')}
                effects.update({'vs_one_'+k:ticks[k] for k in ('shared_ticks','lost_ticks','new_ticks')})
                outcomes.append(dict(queue=measured,sky=sky,rule=rule,**raw,**calls,**effects))
    return {'paced_stereo_frames':schedules,'paced_stereo_outcomes':outcomes}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','model','measurements','output'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    def read(file):
        return closing(sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True))
    with read(a.measurements) as db,read(a.model) as model:
        tables=collect(db,model,a.source)
    a.output.mkdir()
    hashes={}
    for name,rows in tables.items():
        path=a.output/(name+'.csv')
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        hashes[name]=digest(path)
    with (a.output/'summary.local.json').open('x') as f:
        info={k:digest(Path(__file__).with_name(k+'.py')) for k in
              ('paced_stereo_report','stage_report','projective_budget','refresh_summary')}
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),artifacts=hashes,
                  source=digest(a.source),model=digest(a.model),measurements=digest(a.measurements),
                  code=info),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
