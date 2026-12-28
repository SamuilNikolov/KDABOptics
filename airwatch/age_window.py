"""Audit one pre-associated optical/report window from a local JSON file."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .age_provenance import Calibration,compare,decode,pack
from .arrival import seconds


def evaluate(data):
    """Caller supplies one report per unique key in snapshot order, after delivery."""
    calibrations={}
    for spec in data['calibrations']:
        c=Calibration(**spec)
        key=c.clock,c.generation
        if key in calibrations:
            raise ValueError('duplicate clock generation')
        calibrations[key]=c
    start=seconds(data['start'])
    limit=seconds(data['max_age'])
    rows=data['observations']
    if not 1<=len(rows)<=32:
        raise ValueError('one short window required')
    readings=[]
    times=[]
    gaps=[]
    speeds=[]
    for row in rows:
        t=seconds(row['snapshot'])
        times.append(t-start)
        readings.append(decode(row['sample'],t,row.get('tag'),calibrations))
        gaps.append(seconds(row['report_minus_camera_m']))
        speeds.append(seconds(row['camera_speed_mps']))
    # A missing clock tag is never interpreted as evidence of freshness.
    result=compare(gaps,speeds,times,True,pack(readings),mode='required',max_age=limit)
    states=result.classify()
    name=next(k for k,v in states.items() if v)
    answer=dict(state=name,timing=dict(Counter(r.state for r in readings)))
    if name not in ('missing','conflict'):
        answer['timing_bounds_m']=[float(result.lower),float(result.upper)]
    return answer


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('window',type=Path)
    args=p.parse_args()
    print(json.dumps(evaluate(json.loads(args.window.read_text(encoding='utf8'))),allow_nan=False))
