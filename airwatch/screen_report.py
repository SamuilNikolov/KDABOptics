"""Aggregate coverage, harm and response changes on the same complete 1 Hz histories."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .rolling_evidence import PRE
from .screen_study import ARMS,CLOCKS,SHIFTS,STATUS,unpack,votes


def counts(x,base,m):
    if (x.ndim!=2 or x.shape!=base.shape or x.shape[1]!=7 or
            not all(np.isin(y,[-1,0,1,2,3]).all() for y in (x,base))):
        raise ValueError('unmatched confirmation sequences')
    truth=int(np.sign(m)) if abs(m)>=20 else 0
    def outcomes(y):
        hit=y==truth
        wrong=((y<=1)&~hit).any(1)
        decisive=(y<=1).any(1)
        available=(y!=3).any(1)
        return hit.any(1),wrong,decisive,available
    hit,bad,issued,eligible=outcomes(x)
    hit0,bad0,issued0,eligible0=outcomes(base)
    def n(v):
        return int(v.sum())
    return dict(histories=len(x),supported=n(eligible),issued=n(issued),correct=n(hit),wrong=n(bad),
        both=n(hit&bad),correct_only=n(hit&~bad),unresolved=n(eligible&~issued),missing=n(~eligible),
        gained_support=n(eligible&~eligible0),lost_support=n(eligible0&~eligible),
        new_correct=n(hit&~hit0),lost_correct=n(hit0&~hit),new_wrong=n(bad&~bad0),
        avoided_wrong=n(bad0&~bad),avoided_by_silence=n(bad0&~issued),
        changed=n((x!=base).any(1)),early_correct=n((x[:,:3]==truth).any(1)),
        ahead=n((x==1).any(1)),behind=n((x==-1).any(1)),inside=n((x==0).any(1)))


def collect(db):
    settings=json.loads(db.execute("SELECT value FROM meta WHERE key='settings'").fetchone()[0])
    if (tuple(settings['arms'])!=ARMS or tuple(settings['shifts_m'])!=SHIFTS
            or tuple(settings['status'])!=STATUS or tuple(settings['clocks'])!=CLOCKS):
        raise ValueError('different experiment settings')
    for delivery,rig,model in [('assumed','fixed','guarded'),('assumed','fixed','bundled'),
                                ('assumed','moving','guarded'),('timed','moving','guarded')]:
        ids=dict(db.execute('SELECT id,sky FROM takes WHERE rig=? AND profile=? ORDER BY id',(rig,model)))
        if len(ids)!=(15 if rig=='moving' else 55):
            raise ValueError('unmatched recordings')
        for clock in CLOCKS:
            for arm in ARMS:
                arrays=[]
                packets=[]
                for i in ids:
                    r=db.execute('''SELECT status,values_blob FROM signals JOIN votes USING(id,delivery,arm)
                                    WHERE id=? AND delivery=? AND arm=? AND clock=?''',
                                 (i,delivery,arm,clock)).fetchone()
                    packets.append(unpack(r[0]).ravel())
                    arrays.append(votes(r[1])[:,1,:,PRE:])
                values=np.stack(arrays)
                if arm=='legacy':
                    legacy=values
                if arm=='original':
                    grid=values
                control_name='legacy' if arm in ('legacy','original') else 'original'
                control=legacy if control_name=='legacy' else grid
                for sky in ['all',*sorted(set(ids.values()))]:
                    choice=[j for j,k in enumerate(ids) if sky in ('all',ids[k])]
                    exposure=np.bincount(np.concatenate([packets[j] for j in choice]),minlength=len(STATUS))
                    info=dict(delivery=delivery,rig=rig,profile=model,sky=sky,clock=clock,
                              arm=arm,reference=control_name,recordings=len(choice),
                              **{'packets_'+key:int(n) for key,n in zip(STATUS,exposure,strict=True)})
                    current=values[choice]
                    reference=control[choice]
                    for j,m in enumerate(SHIFTS):
                        yield dict(**info,shift_m=m,
                             **counts(current[:,j].reshape(-1,7),reference[:,j].reshape(-1,7),m))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    with read(a.source) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
