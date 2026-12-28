"""Verify simultaneous live outputs against the offline buffered replay and truth."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .live_pair import HZ, SLOTS, assess
from .stereo_acquisition import audit, estimate, px
from .wing_trials import vote


def verify(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete run')
    shot,sky,take=base.name.split('_')
    data=json.loads((base/'live.json').read_text())
    report=data['summary']
    report.setdefault('setup_ms',0.)
    report.setdefault('group',False)
    report.setdefault('ev_shift',0.)
    if (report['shot'],report['sky'])!=(shot,sky):
        raise ValueError('scene mismatch')
    if any(report[k]!=v for k,v in assess(data['timing']).items()):
        raise ValueError('timing summary changed')
    samples=data['samples']
    if [s['slot'] for s in samples]!=[r[0] for r in data['timing']]:
        raise ValueError('missing timing or optical data')
    def camera(i):
        lens=lens_from_record(dict(edge=report['edge'],cameras=data['cameras']),i,True)
        return lens,[],dict(samples=[dict(slot=s['slot'],detections=s['views'][i])
                                    for s in samples])
    cameras=[camera(i) for i in (0,1)]
    end,(first,linked),(xyz,v,ok,spans)=estimate(*cameras,'buffer')
    observed={s['slot']:s for s in samples}
    queries=np.rint(px.pair.replay.QUERIES*HZ).astype(int)
    present=np.isin(queries,list(observed))
    ok&=present
    if end!=report['lock_slot'] or int(ok.sum())!=report['solved']:
        raise ValueError('live lock or query count disagrees with replay')
    emitted={s['slot']:s['prediction'] for s in samples if s['prediction'] is not None}
    if set(emitted)!=set(queries[ok]):
        raise ValueError('different optical output slots')
    for index in np.flatnonzero(ok):
        np.testing.assert_allclose(emitted[queries[index]],[xyz[index],v[index]],atol=1.e-5)
    post=np.array([s>=(end or SLOTS)/HZ for s,_ in linked[1]],bool)
    left=dict(first[1])
    votes={round(t*HZ):vote(left[t]['model'],r['model'])
           for (t,r),use in zip(linked[1],post,strict=True) if use}
    if (len(votes)!=report['matched'] or any(s['label']!=votes.get(s['slot']) for s in samples)
            or sum(x is not None for x in votes.values())!=report['labels']):
        raise ValueError('live pairing or classification changed')
    # Truth first enters after the online and batch outputs agree.
    fleet,start,actor,pos,truth=px.reference(shot)
    near,_=audit(first,linked,fleet,start,actor,post)
    wrong=(spans&~near).any(axis=1)
    stats=px.pair.measure((xyz,v,ok,wrong),truth,*px.pair.basis())
    correct=sum(bool(good) and label==actor for good,label in
                zip(near[post],votes.values(),strict=True))
    late=np.array([s for s,_,c,_,_,done in data['timing'] if done-c>.100])
    result=dict(**report,take=take,unobserved_queries=int((~present).sum()),
                late_solutions=int(np.isin(queries[ok],late).sum()),
                near=int(near[post].sum()),correct=correct,
                **{k:v for k,v in stats.items() if k!='solved'})
    return result,(xyz,v,ok,wrong),data['timing'],(start,actor,pos,truth)


def evaluate(base):
    return verify(base)[0]


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    rows=[evaluate(base) for base in args.trials]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
