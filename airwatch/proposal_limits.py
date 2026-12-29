"""Compare recovery against a reviewed proposal ceiling on two arrival clips."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime
import json
from math import dist,isfinite
from pathlib import Path
import sqlite3

from .field_scale import digest
from .frozen_pairs import create

CUES=('intensity','edges','either','both')
CUT=.40
DDL="""
CREATE TABLE source_frames(source TEXT,frame INTEGER,t_s REAL,offset_s REAL,
 reason TEXT,intensity REAL,edges REAL,spacing_px REAL,review TEXT,
 PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE releases(source TEXT,frame INTEGER,policy TEXT,run_length INTEGER,linked INTEGER,
 state TEXT,issued INTEGER,PRIMARY KEY(source,policy,frame),
 FOREIGN KEY(source,frame) REFERENCES source_frames) WITHOUT ROWID;
CREATE VIEW measurements AS SELECT * FROM source_frames JOIN releases USING(source,frame);
"""


def passes(row,cue):
    a,b=(row[k] for k in CUES[:2])
    keep=[x is not None and isfinite(x) and x>=CUT for x in (a,b)]
    return dict(zip(CUES,(*keep,any(keep),all(keep)),strict=True))[cue]


def linked(a,b):
    if a is None:
        return False
    span=a['spacing_px']
    return (0<b['t_s']-a['t_s']<=.16 and abs(b['spacing_px']/span-1.)<=.10
            and max(dist((a[x],a[y]),(b[x],b[y])) for x,y in [('x1','y1'),('x2','y2')])<=.25*span)


def follow(rows,cue,required):
    if cue not in CUES or required not in (1,2,3):
        raise ValueError('invalid rule')
    last=rows[0]
    length=1
    for row in rows[1:]:
        valid=row['spacing_px'] is not None
        if not valid or not passes(row,cue):
            last=None
            length=0
            reason=row['reason'] if not valid else 'appearance'
            yield row['frame'],length,0,reason,0
            continue
        adjacent=linked(last,row)
        length=length+1 if adjacent else 1
        last=row
        issue=length>=required
        yield row['frame'],length,int(adjacent),'release' if issue else 'pending',int(issue)


def run(a,db,stop):
    db.executescript(DDL)
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as src:
        src.row_factory=sqlite3.Row
        meta={r[0]:json.loads(r[1]) for r in src.execute('SELECT * FROM meta')}
        if meta['study']!='pair_context_v1' or CUT not in meta['settings']['cuts']:
            raise ValueError('wrong context replay')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(meta)),
                     ('protocol',json.dumps(dict(cut=CUT,cues=CUES,split_s=10.,minimum=[1,2,3])))])
        for source in ('bhx','bbu'):
            stop()
            rows=list(src.execute("""SELECT frame,t_s,x1,y1,x2,y2,reason,spacing_px,intensity,edges
                FROM observations WHERE source=? ORDER BY frame""",(source,)))
            paths={cue+str(k):list(follow(rows,cue,k)) for cue in CUES for k in (1,2,3)}
            prior={r[0]:r[1] for r in src.execute("""SELECT frame,issued FROM decisions
                            WHERE source=? AND policy='restart_only'""",(source,))}
            for cue in CUES[:2]:
                paths['after_'+cue]=[(r['frame'],None,None,'prior' if not prior[r['frame']] else
                       'release' if passes(r,cue) else 'appearance',
                        int(bool(prior[r['frame']]) and passes(r,cue))) for r in rows[1:]]
            # The original manual review may only join after the policy streams are frozen.
            reviews=dict(src.execute('SELECT frame,review FROM observations WHERE source=?',(source,)))
            for row in rows[1:]:
                i=row['frame']
                if (reviews[i] is None)!=(row['spacing_px'] is None):
                    raise ValueError('incomplete review')
                db.execute('INSERT INTO source_frames VALUES (?,?,?,?,?,?,?,?,?)',
                      (source,i,row['t_s'],row['t_s']-rows[0]['t_s'],row['reason'],
                       row['intensity'],row['edges'],row['spacing_px'],reviews[i]))
            for policy,stream in paths.items():
                if [r[0] for r in stream]!=[r['frame'] for r in rows[1:]]:
                    raise ValueError('incomplete decisions')
                db.executemany('INSERT INTO releases VALUES (?,?,?,?,?,?,?)',
                    ((source,i,policy,*values) for i,*values in stream))


def collect(db):
    db.row_factory=sqlite3.Row
    for source,policy in db.execute('SELECT DISTINCT source,policy FROM releases ORDER BY source,policy'):
        rows=list(db.execute('SELECT * FROM measurements WHERE source=? AND policy=? ORDER BY frame',
                            (source,policy)))
        for window in ('all','first10','later'):
            data=[r for r in rows if window=='all' or (r['offset_s']<=10.)==(window=='first10')]
            candidates=Counter(x['review'] for x in data)
            confirmed=Counter(x['review'] for x in data if x['issued'])
            if confirmed[None]:
                raise ValueError('unreviewed release')
            def since(pred):
                t=[x['offset_s'] for x in data if x['review']=='both' and pred(x)]
                return round(data[-1]['offset_s']-max(t),4) if t else None
            yield dict(source=source,policy=policy,window=window,scheduled=len(data),no_candidate=candidates[None],
                 correct_possible=candidates['both'],wrong_proposed=candidates['wrong'],
                 uncertain_proposed=candidates['uncertain'],correct=confirmed['both'],wrong=confirmed['wrong'],
                 uncertain=confirmed['uncertain'],pending=sum(x['state']=='pending' for x in data),
                 correct_withheld=candidates['both']-confirmed['both'],
                 best_tail_s=since(lambda r:True),tail_s=since(lambda r:r['issued']))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    files=dict(source=a.source,code=Path(__file__),frozen_pairs=Path(__file__).with_name('frozen_pairs.py'))
    create(a,'proposal_limits_v1',files,lambda db,stop:run(a,db,stop))
    with closing(sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        data=list(collect(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    with proof.open('x') as f:
        json.dump(dict(version=1,study=digest(a.output),csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
