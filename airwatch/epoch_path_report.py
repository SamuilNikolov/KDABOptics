"""Matched errors over usable measurements, distinct losses and recovered comparisons."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .epoch_path import REASONS
from .epoch_path_study import CLOCKS,METHODS,read
from .field_scale import digest
from .refresh_summary import average,quantile


def summarize(rows):
    if not rows:
        return dict.fromkeys(('mae_along_m','mae_across_m','mae_vertical_m','mae_speed_mps',
          'mae_displacement_m','bias_displacement_m','p95_displacement_m','mae_station_m',
          'mean_width_m','in_range','false','unresolved','minus25','plus25'))
    low,high=np.array([(x['low_m'],x['high_m']) for x in rows]).T
    mid=(low+high)*.5
    delta=(mid-np.array([x['noise_m'] for x in rows])).tolist()
    results={'mae_'+k:average([abs(x[k]) for x in rows])
             for k in ('along_m','across_m','vertical_m','speed_mps')}
    return dict(results,mae_displacement_m=average(abs(mid).tolist()),
                bias_displacement_m=average(mid.tolist()),p95_displacement_m=quantile(abs(mid).tolist(),.95),
                mae_station_m=average(list(map(abs,delta))),mean_width_m=average((high-low).tolist()),
                in_range=int(((low<=0.)&(high>=0.)).sum()),
                false=int(((low>=20.)|(high<=-20.)).sum()),
                unresolved=int(((high>-20.)&(low<20.)&((low<=-20.)|(high>=20.))).sum()),
                minus25=int(((high>-20.)&(high<=5.)).sum()),
                plus25=int(((low<20.)&(low>=-5.)).sum()))


def collect(db):
    db.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if (meta['study']!='epoch_path_v1' or meta['rules']['methods']!=list(METHODS)
            or meta['hashes']['epoch_path']!=digest(Path(__file__).with_name('epoch_path.py'))):
        raise ValueError('unexpected protocol')
    groups=list(db.execute('SELECT DISTINCT config,sky FROM takes ORDER BY config,sky'))
    subsets=[('all','all')]
    for j,key in enumerate(('config','sky')):
        subsets.extend((key,s) for s in sorted({x[j] for x in groups}))
    for clock in CLOCKS:
        data={}
        for method in METHODS:
            rows=list(db.execute('SELECT * FROM results WHERE clock=? AND method=? ORDER BY id,draw,j',
                                 (clock,method)))
            if len(rows)!=26880 or any(r['status'] not in REASONS for r in rows):
                raise ValueError('incomplete comparison')
            data[method]={(r['id'],r['draw'],r['j']):r for r in rows}
        if data['project'].keys()!=data['path'].keys():
            raise ValueError('mismatched reports')
        for key,name in subsets:
            ids=[k for k,r in data['path'].items() if key=='all' or r[key]==name]
            common=[k for k in ids if all(data[m][k]['status']=='used' for m in METHODS)]
            for method,rows in data.items():
                counts=Counter(rows[k]['status'] for k in ids)
                valid=[rows[k] for k in ids if rows[k]['status']=='used']
                shared=[rows[k] for k in common]
                unpaired=[rows[k] for k in ids if rows[k]['status']=='used' and
                          data['path' if method=='project' else 'project'][k]['status']!='used']
                count={label:counts[label] for label in REASONS}
                out=dict(clock=clock,grouping=key,condition=name,method=method,scheduled=len(ids),
                         paired=len(common),exclusive=len(unpaired),**count)
                for prefix,subset in [('paired_',shared),('all_',valid)]:
                    out.update({prefix+k:v for k,v in summarize(subset).items()})
                yield out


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
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                     csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
