"""Common fresh-output CLI for paired local SQLite studies with public CSV summaries."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from .anchor_comparison import write
from .field_scale import digest
from .frozen_pairs import create


def meta(db):
    return {k:json.loads(v) for k,v in db.execute('SELECT key,value FROM meta')}


def inherit(db,parent,study,settings,checks):
    prior=meta(parent)
    own=meta(db)['hashes']
    if prior['study']!=study or any(prior['hashes'][k]!=own[k] for k in checks):
        raise ValueError('incompatible input archives or source version')
    db.executemany('INSERT INTO meta VALUES (?,?)',
                   [('parent',json.dumps(prior)),('settings',json.dumps(settings))])
    return prior


def execute(description,study,inputs,modules,run):
    """The supplied run builds tables and appends reviewed aggregate rows in memory."""
    p=argparse.ArgumentParser(description=description)
    for key in (*inputs,'output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists() or a.csv.suffix!='.csv':
        p.error('fresh CSV and provenance paths required')
    files={k:getattr(a,k) for k in inputs}
    for k in (*modules,'trial_archive','anchor_comparison','frozen_pairs','field_scale','distinct_study'):
        files[k]=Path(__file__).with_name(k+'.py')
    rows=[]
    def process(db,stop):
        run(a,db,stop,rows)
        if not rows or any(r.keys()!=rows[0].keys() for r in rows):
            raise ValueError('missing or incompatible summary rows')
    create(a,study,files,process)
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,study=study,utc=datetime.now(timezone.utc).isoformat(),
                       source=digest(a.output),csv=digest(a.csv),code=digest(Path(__file__))),f)
