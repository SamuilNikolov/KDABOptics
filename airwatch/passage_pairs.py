"""Build matched cross-model transitions, one aggregate per configuration and sky."""
import argparse
import csv
import json
from pathlib import Path
import sqlite3

from .check_weather_grid import CONFIGS,SKIES
from .sky_crossover import contrast,verify


def pairs(db):
    if json.loads(db.execute("SELECT value FROM metadata WHERE key='protocol'").fetchone()[0])!='weather_crossover_v1':
        raise ValueError('wrong dataset')
    verify(db)
    db.row_factory=sqlite3.Row
    for config in CONFIGS:
        for sky in SKIES:
            def join(table,key,condition):
                def records(profile):
                    return list(db.execute(f"""SELECT * FROM {table} WHERE config=? AND sky=?
                           AND profile=? {condition} ORDER BY {key}""",(config,sky,profile)))
                data=list(zip(records('bundled'),records('guarded'),strict=True))
                keys=[key,'source_sha256','cohort','seed_hex','start_s','aircraft','inputs_sha256']
                if any(any(a[k]!=b[k] for k in keys) for a,b in data):
                    raise ValueError('mismatched images or perturbations')
                return data
            states=join('optical','tick','AND tick BETWEEN 15 AND 125 AND tick%10=5')
            trials=join('radio','draw','')
            if len(states)!=12 or len(trials)!=256:
                raise ValueError('incomplete cell')
            yield dict(weather=sky,config=config,scheduled=12,draws=256,**contrast(states,trials))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        data=list(pairs(db))
    finally:
        db.close()
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    print('Checked',len(data),'model pairs')


if __name__=='__main__':
    main()
