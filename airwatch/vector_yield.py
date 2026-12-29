"""Availability, including missing states, and a constant-runway-course diagnostic."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime, timezone
import json
from math import atan2, degrees
from pathlib import Path
import sqlite3

from .field_scale import digest

REASONS = ('before_lock','fit_rejected','sparse','no_image','no_track')


def measure(rows, axis_deg):
    def mean(values):
        return round(sum(values)/len(values),6) if values else None
    states = Counter(r['status'] for r in rows)
    if set(states) - {'supported',*REASONS} or not rows:
        raise ValueError('unexpected status or group')
    good = [r for r in rows if r['status']=='supported']
    if len(good)!=sum(r['position_m'] is not None for r in rows):
        raise ValueError('inconsistent support')
    angular = [r for r in good if r['track_deg'] is not None]
    fixed = [abs((axis_deg-degrees(atan2(r['ve'],r['vn']))+180.)%360.-180.) for r in angular]
    return dict(scheduled=len(rows), supported=len(good), **{k:states[k] for k in REASONS},
                **{f'under_{m}m':sum(r['position_m']<m for r in good) for m in (5,10,20)},
                at_least_20m=sum(r['position_m']>=20 for r in good),
                mean_position_m=mean([r['position_m'] for r in good]),
                max_position_m=max((r['position_m'] for r in good),default=None),
                height_mae_m=mean([abs(r['vertical_m']) for r in good]),
                ground_speed_mae_mps=mean([abs(r['ground_speed_mps']) for r in good]),
                climb_mae_mps=mean([abs(r['climb_mps']) for r in good]),
                angular=len(angular), track_mae_deg=mean([abs(r['track_deg']) for r in angular]),
                constant_mae_deg=mean(fixed))


def collect(db):
    db.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='vector_study_v1':
        raise ValueError('unexpected study')
    axis=degrees(atan2(*meta['parent']['rules']['axis'][:2]))
    for rig,profile,method in db.execute("""SELECT DISTINCT rig,profile,method FROM results
            WHERE method IN ('anchor','cap4','center_x','blend') ORDER BY 1,2,3"""):
        data=list(db.execute("""SELECT r.config,r.sky,r.status,r.position_m,r.vertical_m,
            r.ground_speed_mps,r.climb_mps,r.track_deg,t.ve,t.vn FROM results r
            JOIN targets t USING(config,tick)
            WHERE rig=? AND profile=? AND method=? ORDER BY r.config,r.sky,r.tick""",
            (rig,profile,method)))
        if len(data)!=(1965 if rig=='moving' else 7205):
            raise ValueError('incomplete recording grid')
        for config in ['all',*sorted({r['config'] for r in data})]:
            rows=[r for r in data if config=='all' or r['config']==config]
            for sky in ['all',*sorted({r['sky'] for r in rows})]:
                group=[r for r in rows if sky=='all' or r['sky']==sky]
                yield dict(rig=rig,profile=profile,method=method,config=config,sky=sky,
                           **measure(group,axis))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(collect(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
