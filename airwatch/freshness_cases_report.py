"""Common-history onset decisions and residual uncertainty under varying unobserved age."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .freshness_cases import CLOCKS, plans
from .rolling_evidence import CHANGE, N, PRE
from .rolling_study import DRAWS
from .screen_report import counts
from .screen_study import unpack, votes
from .screen_vote import SHIFTS


def stats(b):
    if (b.ndim!=3 or b.shape[-2:]!=(N,2) or np.isinf(b).any()
            or np.any(np.isnan(b[...,0])!=np.isnan(b[...,1])) or np.any(b[...,0]>b[...,1])):
        raise ValueError('invalid intervals')
    after=b[:,CHANGE:]
    lo,hi=after[np.isfinite(after[:,:,0])].T
    mid=(lo+hi)/2
    def average(x):
        return round(float(np.mean(x)),5) if len(x) else None
    return dict(reports=len(mid),bias_m=average(mid),mae_m=average(np.abs(mid)),width_m=average(hi-lo),
                covers=int(((lo<=0.)&(hi>=0.)).sum()),
                p95_m=round(float(np.quantile(np.abs(mid),.95)),5) if len(mid) else None)


def collect(db):
    settings=json.loads(db.execute("SELECT value FROM meta WHERE key='settings'").fetchone()[0])
    if (settings['clocks']!=list(CLOCKS) or settings['cases']!=list(map(list,plans()))
            or settings['shifts_m']!=list(SHIFTS)):
        raise ValueError('different scenarios')
    takes=list(db.execute('SELECT id,sky FROM takes ORDER BY id'))
    if len(takes)!=15:
        raise ValueError('missing sources')
    for clock in CLOCKS:
        for shape,ms in plans():
            block=list(db.execute('''SELECT id,interval,votes FROM evidence
                         WHERE clock=? AND profile=? AND peak_ms=? ORDER BY id''',(clock,shape,ms)))
            if [r[0] for r in block]!=[r[0] for r in takes]:
                raise ValueError('unmatched recordings')
            b=np.stack([unpack(r[1],(DRAWS,N,2),'<f8') for r in block])
            results=np.stack([votes(r[2])[:,1,:,PRE:] for r in block])
            if not ms:
                control=results
                prefix=b[:,:,:CHANGE]
            if not np.array_equal(prefix,b[:,:,:CHANGE],equal_nan=True):
                raise ValueError('changed prehistory')
            for sky in ['all']+sorted(set(k for _,k in takes)):
                ids=[j for j,(_,k) in enumerate(takes) if sky in ('all',k)]
                info=stats(b[ids].reshape(-1,N,2))
                for j,shift in enumerate(SHIFTS):
                    a=results[ids,j].reshape(-1,N-CHANGE)
                    ref=control[ids,j].reshape(-1,N-CHANGE)
                    yield dict(profile=shape,peak_ms=ms,sky=sky,clock=clock,shift_m=shift,
                               recordings=len(ids),**info,**counts(a,ref,shift))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output required')
    with read(a.source) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
