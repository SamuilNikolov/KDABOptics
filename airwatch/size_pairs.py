"""Cross-model width-trend comparisons at identical ranges and exposure ticks."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import sqlite3
from statistics import median


def collect(db):
    db.row_factory=sqlite3.Row
    pairs=defaultdict(dict)
    for r in db.execute("""SELECT sha,profile,seed,start_s,eye,focal,tick,slant_m,aspect_deg,
                 estimated_m,range_error_pct FROM estimates JOIN measurements USING(id,tick,eye)
                 JOIN recordings USING(id) WHERE method='width_trend' AND stage='evaluation' AND split='held'"""):
        pair=pairs[r['eye'],r['focal'],r['sha'],r['tick']]
        if r['profile'] in pair:
            raise ValueError('duplicate frame')
        pair[r['profile']]=r
    groups=defaultdict(list)
    for (eye,z,_,_),data in pairs.items():
        r=next(iter(data.values()))
        if any(r[k]!=s[k] for s in data.values() for k in ('slant_m','aspect_deg','seed','start_s')):
            raise ValueError('different evaluation point')
        a=abs(r['aspect_deg'])
        angle='lt5' if a<5 else '5to10' if a<10 else 'ge10'
        for subset in ('all',angle):
            for profile,row in data.items():
                groups[eye,z,subset,'own',profile].append(row)
                if set(data)=={'bundled','guarded'}:
                    groups[eye,z,subset,'common',profile].append(row)
    for (eye,z,angle,support,profile),rows in sorted(groups.items()):
        m=[abs(r['estimated_m']-r['slant_m']) for r in rows]
        yield dict(eye=eye,focal=z,angle=angle,support=support,profile=profile,
                   exposures=len(rows),recordings=len({r['sha'] for r in rows}),
                   passages=len({(r['seed'],r['start_s']) for r in rows}),
                   median_range_m=round(median(r['slant_m'] for r in rows),4),
                   median_abs_m=round(median(m),4),over20=sum(v>20 for v in m),
                   median_abs_pct=round(median(abs(r['range_error_pct']) for r in rows),6))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(collect(db))
    finally:
        db.close()
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Prepared',len(rows),'range summaries')


if __name__=='__main__':
    main()
