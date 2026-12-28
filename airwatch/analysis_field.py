"""Compare model votes on the same real frames with an explicitly supplied family."""
import argparse
import csv
import json
from pathlib import Path
import sqlite3

METHODS=('gradient_choice','silhouette_jet_family','raw_family_vote','display_family')


def summarize(observations,reference):
    """The reference applies to one clip. Missing labels are withheld."""
    rows=list(observations)
    if not rows or not reference or reference=='other':
        raise ValueError('need a nonempty set and a reference family')
    for method in METHODS:
        calls=[r[method] for r in rows]
        base=[r[METHODS[0]] for r in rows]
        if any(x is not None and (not isinstance(x,str) or not x.strip()) for x in calls):
            raise ValueError('invalid family vote')
        correct=sum(x==reference for x in calls)
        withheld=calls.count(None)
        matched=[(a==reference,b==reference) for a,b in zip(base,calls) if a and b]
        yield dict(method=method,frames=len(rows),correct=correct,wrong=len(rows)-correct-withheld,
                   withheld=withheld,other=sum(r[method]=='other' for r in rows),
                   shared_calls=len(matched),both_correct=matched.count((True,True)),
                   improved=matched.count((False,True)),lost=matched.count((True,False)),
                   both_wrong=matched.count((False,False)))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--reference',required=True)
    a=p.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        records=db.execute("SELECT clip,values_json FROM field_measurements WHERE channel='recognition'").fetchall()
        if len({c for c,_ in records})!=1:
            raise ValueError('need one single-family clip')
        rows=list(summarize((json.loads(x) for _,x in records),a.reference))
    finally:
        db.close()
    with a.output.open('x',newline='') as file:
        w=csv.DictWriter(file,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
