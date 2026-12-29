"""Audit a zoom-induced type reversal and width-based vetoes at the original stereo lock."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from optics import lens_from_record
from .frozen_pairs import create
from .pair_labels import project,veto
from .reserve_protocol import digest
from .wing_trials import vote

RULES=('raw','upper','strict','agree')
DDL="""
CREATE TABLE samples(sha TEXT,mode TEXT,tick INTEGER,t_s REAL,status TEXT,aircraft TEXT,
 config TEXT,sky TEXT,trace TEXT,seed_hex TEXT,a TEXT,b TEXT,width_a_px REAL,width_b_px REAL,
 width_a_m REAL,width_b_m REAL,raw TEXT,upper TEXT,strict TEXT,agree TEXT,
 PRIMARY KEY(sha,mode,tick)) WITHOUT ROWID;
"""


def decide(a,b,span_a,span_b):
    label=vote(a,b)
    return (label,veto(label,span_a,span_b,'upper'),veto(label,span_a,span_b,'strict'),
            label if a==b else None)


def extents(lenses,rows):
    if not rows:
        return {}
    views=[]
    for i,suffix in enumerate(('a','b')):
        views.append((lenses[i],[(r['slot']/30.,dict(anchor_px=[r[suffix+'x'],r[suffix+'y']],
                      width_px=r['width_'+suffix])) for r in rows],{}))
    widths=project(*views)[1]
    return {r['slot']:(r,*w) for r,w in zip(rows,widths,strict=True)}


def populate(a,db,stop):
    db.executescript(DDL)
    src=sqlite3.connect(a.parent.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        src.row_factory=sqlite3.Row
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        if meta['study'] not in ('refresh_archive_v1','refresh_audit_v1'):
            raise ValueError('expected zoom audit')
        db.execute('INSERT INTO meta VALUES (?,?)',('parent',json.dumps(meta)))
        for source in src.execute("SELECT * FROM sources JOIN runs USING(sha) WHERE mode='trim'"):
            stop()
            sha=source['sha']
            path=a.fixed/('job%03d'%source['job'])/'motion.json'
            if digest(path)!=source['trace']:
                raise ValueError('wrong fixed reference')
            ref=json.loads(path.read_bytes())
            camera=dict(edge=ref['summary']['edge'],cameras=ref['cameras'])
            lenses=[lens_from_record(camera,i,True) for i in (0,1)]
            if any(l.model!=1 for l in lenses):
                raise ValueError('expected pinholes')
            for mode,trace in src.execute("""SELECT mode,trace FROM runs JOIN methods USING(mode)
                                            WHERE sha=? AND policy='locked'""",(sha,)):
                pairs=extents(lenses,list(src.execute(
                    'SELECT * FROM pairs WHERE sha=? AND mode=? AND slot%3=0 ORDER BY slot',(sha,mode))))
                rows=src.execute('SELECT * FROM states WHERE sha=? AND mode=? ORDER BY tick',(sha,mode))
                for t,r in enumerate(rows):
                    item=pairs.get(round(r['t_s']*30))
                    if item is None:
                        payload=(None,)*10
                    else:
                        pair,x,y=item
                        left,right=pair['vote_a'],pair['vote_b']
                        payload=(left,right,pair['width_a'],pair['width_b'],x,y,*decide(left,right,x,y))
                    if r['tick']!=t or (r['status']!='missing' and r['vote']!=payload[6]):
                        raise ValueError('mismatched vote')
                    row=(sha,mode,t,r['t_s'],r['status'],source['aircraft'],source['config'],
                         source['sky'],trace,source['seed_hex'],*payload)
                    db.execute('INSERT INTO samples VALUES ('+','.join(['?']*20)+')',row)
        n=5 if meta['study']=='refresh_audit_v1' else 4
        if db.execute('SELECT count(*) FROM samples').fetchone()[0]!=n*1965:
            raise ValueError('incomplete schedules')
    finally:
        src.close()


def longest(rows,rule):
    """Longest uninterrupted run of the same wrong vote at 10 Hz within one take."""
    run=top=0
    prev=None
    for r in rows:
        value=r[rule]
        wrong=r['status']=='supported' and value is not None and value!=r['aircraft']
        key=(r['sha'],value)
        run=0 if not wrong else run+1 if key==prev else 1
        top=max(top,run)
        prev=key
    return top


def summary(db):
    db.row_factory=sqlite3.Row
    for mode, in db.execute('SELECT DISTINCT mode FROM samples ORDER BY mode'):
        for group in ('all','sunset_crossing','remaining'):
            rows=list(db.execute("""SELECT * FROM samples WHERE mode=?
                        AND (?='all' OR (config='crossing' AND sky='sunset')=(?='sunset_crossing'))
                        ORDER BY sha,tick""",(mode,group,group)))
            valid=[r for r in rows if r['status']=='supported']
            paired=[r for r in valid if r['width_a_px'] is not None]
            for rule in (*RULES,'a','b'):
                labels=[r for r in valid if r[rule] is not None]
                good=sum(r[rule]==r['aircraft'] for r in labels)
                widths=[min(r['width_a_m'],r['width_b_m']) for r in labels if r[rule]=='DA62']
                yield dict(group=group,mode=mode,rule=rule,scheduled=len(rows),supported=len(valid),
                    paired=len(paired),correct=good,wrong=len(labels)-good,withheld=len(valid)-len(labels),
                    longest_wrong=longest(rows,rule),
                    a320_votes=sum(r[rule]=='A320neo' for r in labels),
                    b739_votes=sum(r[rule]=='B739' for r in labels),da62_votes=len(widths),
                    da62_min_width_m=round(min(widths),3) if widths else None,
                    da62_max_width_m=round(max(widths),3) if widths else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('parent','fixed','output','csv'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.csv.exists():
        p.error('new output required')
    files={k:Path(__file__).with_name(k+'.py') for k in
           ('scale_votes','geometry','wing_trials','pair_labels','recordings','pair_trials')}
    files.update(parent=a.parent,optics=Path(__file__).resolve().parents[1]/'optics.py')
    create(a,'scale_votes_v1',files,lambda db,stop:populate(a,db,stop))
    db=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(summary(db))
    finally:
        db.close()
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Verified',len(rows),'vote counts')


if __name__=='__main__':
    main()
