"""Fresh histories for comparing increasing and decreasing unreported age."""
import argparse
import csv
from pathlib import Path

from .latency_study import batches
from .transfer_model import load
from .transfer_data import held,extra,CASES
from .transfer_eval import summarize
from .transfer_train import known,collect_controls,calibrate

REPEAT = (10400,48)
RECUT = (10500,32)


def run(bank,other,path):
    fitted = load(path)
    controls = collect_controls(known(bank,RECUT))
    models = {k:fitted[k] for k in ('continuous','reflected')}
    pair = dict(left=models['continuous'],right=models['reflected'])
    models['average'] = dict(pair,kind='average')
    for m in models.values():
        calibrate(controls,m)
    models['consensus'] = dict(pair,kind='consensus')
    fixed = (r for r in batches(bank,*REPEAT) if held(r['clip']) and r['profile'] in CASES)
    yield from summarize(fixed,models)
    yield from summarize(extra(other,'replication'),models)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('bank','other','model','out'):
        p.add_argument(key,type=Path)
    args = p.parse_args()
    rows = list(run(args.bank,args.other,args.model))
    with args.out.open('x',encoding='utf8',newline='') as f:
        out = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)
