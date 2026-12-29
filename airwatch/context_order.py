"""Move an appearance check outside the tracker's history and perturb the same streams."""
import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import datetime
import json
from math import floor
from pathlib import Path
import sqlite3

from .continuous_pair import screen
from .frozen_pairs import create
from .pair_context import SOURCES,SCORES

THRESHOLD=.40
METHODS=('original','before_intensity','after_intensity','before_edges','after_edges')
DDL="""
CREATE TABLE scenarios(id INTEGER PRIMARY KEY,source TEXT,offset_s INTEGER,
 start_s REAL,duration_s REAL,removed INTEGER,UNIQUE(source,offset_s,duration_s));
CREATE TABLE observations(source TEXT,frame INTEGER,t_s REAL,proposal TEXT,
 intensity REAL,edges REAL,review TEXT,PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE outputs(id INTEGER REFERENCES scenarios,frame INTEGER,method TEXT,
 state TEXT,issued INTEGER,reason TEXT,PRIMARY KEY(id,method,frame)) WITHOUT ROWID;
CREATE VIEW joined AS SELECT s.*,o.frame,o.method,o.state,o.issued,o.reason,d.t_s,d.review,
 d.proposal,d.intensity,d.edges FROM outputs o JOIN scenarios s USING(id)
 JOIN observations d USING(source,frame);
"""


def grid(rows):
    first=rows[0][1]
    yield 0,first,0.
    for duration in (.5,1.5):
        for k in range(1,1+floor(rows[-1][1]-first-duration+1e-8)):
            yield k,first+k,duration


def mask(rows,start,duration):
    for row in rows:
        if start-1.e-8<=row[1]<start+duration-1.e-8 and row[-1] is not None:
            yield (*row[:-2],'outage',None)
        else:
            yield row


def veto(value):
    if value is None:
        return 'no_context'
    return 'appearance' if value<THRESHOLD else None


def decide(rows,features):
    original=list(screen(rows,'restart_only'))
    for i,*_,state,issue in original[1:]:
        yield i,'original',state,issue,state
    for j,cue in enumerate(SCORES):
        rejected={r[0]:veto(features[r[0]][j]) for r in rows[1:] if r[-1] is not None}
        filtered=[(*r[:-2],rejected[r[0]],None) if rejected.get(r[0]) else r for r in rows]
        for i,*_,state,issue in list(screen(filtered,'restart_only'))[1:]:
            yield i,'before_'+cue,state,issue,state
        for i,*_,state,issue in original[1:]:
            block=rejected.get(i) if issue else None
            yield i,'after_'+cue,state,int(issue and block is None),block or state


def run(a,db,stop):
    db.executescript(DDL)
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as src:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        if meta['study']!='pair_context_v1' or THRESHOLD not in meta['settings']['cuts']:
            raise ValueError('unexpected archive')
        db.executemany('INSERT INTO meta VALUES (?,?)',[
            ('parent',json.dumps(meta)),('settings',json.dumps(dict(threshold=THRESHOLD,
             methods=METHODS,time='seconds since presentation origin',randomization='none')))])
        for source in SOURCES:
            args=(source,)
            rows=list(src.execute("""SELECT frame,t_s,x1,y1,x2,y2,score,side,reason,spacing_px
                  FROM observations WHERE source=? ORDER BY frame""",args))
            features={i:(x,y) for i,x,y in src.execute(
                'SELECT frame,intensity,edges FROM observations WHERE source=?',args)}
            for offset,start,duration in grid(rows):
                stop()
                stream=list(mask(rows,start,duration))
                removed=sum(r[-2]=='outage' for r in stream)
                key=db.execute('INSERT INTO scenarios VALUES (NULL,?,?,?,?,?)',
                               (source,offset,start,duration,removed)).lastrowid
                outcomes=list(decide(stream,features))
                if len(outcomes)!=(len(rows)-1)*len(METHODS):
                    raise ValueError('incomplete challenge')
                if duration==0:
                    for method,parent in [('original','restart_only'),('before_intensity','intensity40'),
                                          ('before_edges','edges40')]:
                        ref=list(src.execute("""SELECT frame,reason,issued FROM decisions
                               WHERE source=? AND policy=? ORDER BY frame""",(source,parent)))
                        if ref!=[(i,state,v) for i,m,state,v,_ in outcomes if m==method]:
                            raise ValueError('natural replay changed')
                db.executemany('INSERT INTO outputs VALUES (?,?,?,?,?,?)',((key,*r) for r in outcomes))
            # No reviews enter candidate selection, dropout timing or the two tracking paths.
            db.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?,?)',
              src.execute('SELECT source,frame,t_s,reason,intensity,edges,review FROM observations WHERE source=?',args))
            db.commit()
            print('Finished natural and masked replays',flush=True)
    if db.execute("""SELECT count(*) FROM joined WHERE issued=1 AND review IS NULL""").fetchone()[0]:
        raise ValueError('missing decision review')


def summarize(db):
    for source in SOURCES:
        for duration in (0.,.5,1.5):
            # Count every scheduled variant. Also report whether the mask hit a candidate at all.
            keys=list(db.execute('SELECT id,removed FROM scenarios WHERE source=? AND duration_s=? ORDER BY id',
                                 (source,duration)))
            result={m:Counter() for m in METHODS}
            for key,removed in keys:
                decisions={m:{} for m in METHODS}
                for i,m,issued,review in db.execute('SELECT frame,method,issued,review FROM joined WHERE id=?',(key,)):
                    decisions[m][i]=(issued,review)
                base=decisions['original']
                if not base or any(d.keys()!=base.keys() for d in decisions.values()):
                    raise ValueError('unmatched decisions')
                for method,path in decisions.items():
                    c=result[method]
                    any_wrong=False
                    any_unknown=False
                    for i,(issued,tag) in path.items():
                        c['scheduled']+=1
                        if issued:
                            c[tag]+=1
                            any_wrong|=tag=='wrong'
                            any_unknown|=tag=='uncertain'
                        if base[i][0]!=issued:
                            c[('gained_' if issued else 'lost_')+tag]+=1
                        if method.startswith('after_'):
                            if issued>base[i][0]:
                                raise ValueError('filter added a release')
                            prior=decisions[method.replace('after_','before_')][i][0]
                            if prior!=issued:
                                c[('only_after_' if issued else 'only_before_')+tag]+=1
                    c['with_wrong']+=any_wrong
                    c['with_uncertain']+=any_unknown
            for method,c in result.items():
                out=dict(source=source,duration_s=duration,method=method,schedules=len(keys),
                         affecting_proposals=sum(r>0 for k,r in keys),removed=sum(r for k,r in keys))
                for col in ('scheduled','with_wrong','with_uncertain'):
                    out[col]=c[col]
                for prefix in ('','gained_','lost_','only_after_','only_before_'):
                    for tag in ('both','wrong','uncertain'):
                        k=prefix+tag
                        out[k]=None if prefix.startswith('only_') and not method.startswith('after_') else c[k]
                yield out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','output','csv'):
        p.add_argument(k,type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if a.csv.exists():
        p.error('use a fresh aggregate path')
    files={k:Path(__file__).with_name(k+'.py') for k in
           ('context_order','continuous_pair','pair_context','frozen_pairs')}
    create(a,'context_order_v1',dict(files,source=a.source),lambda db,stop:run(a,db,stop))
    with closing(sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(summarize(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
