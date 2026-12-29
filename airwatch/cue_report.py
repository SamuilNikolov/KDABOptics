"""Matched optical, radio and correction comparisons for a shared image point test."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .anchor_comparison import optical,radio,write
from .cue_direction import RULES
from .field_scale import digest
from .refresh_summary import quantile


def matched(db,ids,table,field):
    sql=f"SELECT * FROM {table} WHERE id=? AND method=? ORDER BY {field}"
    def ok(r):
        return r['status']=='supported' if field=='tick' else r['low_m'] is not None
    common=None
    counts={}
    size=131 if field=='tick' else 256
    for m in RULES:
        rows=[r for i in ids for r in db.execute(sql,(i,m))]
        if [(r['id'],r[field]) for r in rows]!=[(i,j) for i in ids for j in range(size)]:
            raise ValueError('incorrect schedule')
        have={(r['id'],r[field]) for r in rows if ok(r)}
        counts[m]=len(have)
        common=have if common is None else common&have
    return common,counts


def groups(takes,rig):
    yield 'all','all',takes
    for col in ('config','sky'):
        for value in sorted({r[col] for r in takes}):
            yield col,value,[r for r in takes if r[col]==value]
    if rig=='fixed':
        for value in (0,1):
            yield 'also_rotated',str(value),[r for r in takes if r['overlap']==value]


def collect(db):
    db.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if (meta['study']!='cue_direction_v1' or meta['rules']['methods']!=list(RULES)
            or meta['hashes']['cue_direction']!=digest(Path(__file__).with_name('cue_direction.py'))):
        raise ValueError('different study or methods')
    for rig,profile,n in [('moving','guarded',15),('fixed','guarded',55),('fixed','bundled',55)]:
        takes=list(db.execute('SELECT * FROM takes WHERE rig=? AND profile=? ORDER BY id',(rig,profile)))
        if len(takes)!=n:
            raise ValueError('missing recording')
        for field,value,subset in groups(takes,rig):
            ids=[r['id'] for r in subset]
            points,npos=matched(db,ids,'epochs','tick')
            calls,ncalls=matched(db,ids,'draws','draw')
            stats=[db.execute("""SELECT count(*),coalesce(sum(same_sign),0),
                   coalesce(sum(same_sign AND abs(center_m)<abs(learned_m)),0)
                   FROM cues WHERE id=?""",(i,)).fetchone() for i in ids]
            pairs,same,smaller=map(sum,zip(*stats))
            for m in RULES:
                def selected(table,field,support):
                    for i in ids:
                        for r in db.execute(f'SELECT * FROM {table} WHERE id=? AND method=? ORDER BY {field}',(i,m)):
                            if (i,r[field]) in support:
                                yield r
                p=list(selected('epochs','tick',points))
                d=list(selected('draws','draw',calls))
                yield dict(rig=rig,profile=profile,grouping=field,condition=value,method=m,
                    recordings=len(ids),passages=len({(r['seed'],r['start_s']) for r in subset}),
                    pairs=pairs,agree=same,smaller=smaller,ticks=len(ids)*131,positions=npos[m],
                    shared_ticks=len(p),far=sum(abs(r['along_m'])>=20. for r in p),
                    tail_m=quantile([abs(r['along_m']) for r in p],.95),**optical(p),
                    scheduled=len(ids)*256,usable=ncalls[m],shared=len(d),**radio(d))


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
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),db=digest(a.source),
                       csv=digest(a.csv),code={k:digest(Path(__file__).with_name(k+'.py'))
                       for k in ('cue_report','anchor_comparison','refresh_summary')}),f)


if __name__=='__main__':
    main()
