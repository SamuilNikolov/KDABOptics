"""Offline counterfactual report replay against the SAME frozen pixel predictions."""
import argparse
import csv
import json
from collections import Counter

import numpy as np

from flight import Fleet
from sitegeo import llh
from .compare import Compare, Reports
from .geometry import unit
from .recordings import STORE, WORK, Recording, read
from .score import table


def reference(rec,scenario):
    """Illustrative simulation only. Never sends packets or changes the renderer."""
    name = read(rec.path/'trial.json')['actor']
    t = rec.scene[0]+np.arange(-1,int(np.ceil(np.ptp(rec.scene)*5))+2)*.2
    xyz = Fleet().at(t)[name][:,:3].copy()
    eye = rec.lenses[0].eye
    ray = unit(xyz-eye)
    right = unit(np.cross(ray,[0,0,1]))
    use = t>=rec.scene[0]+6.
    if scenario=='lateral':
        xyz[use] += right[use]*25
    elif scenario=='radial':
        xyz[use] += ray[use]*150
    elif scenario=='gap':
        keep = ~use | (t>=rec.scene[0]+10.)
        xyz,t = xyz[keep],t[keep]
    elif scenario!='nominal':
        raise ValueError(scenario)
    return [dict(id='sim01',t=float(stamp),lon=float(x),lat=float(y),h=float(h))
            for stamp,(x,y,h) in zip(t,llh(xyz))]


def replay(rec,observations,rows):
    feed = Reports()
    for row in rows:
        feed.add(row)
    compare = Compare()
    for frame in observations:
        i = frame['frame']
        stamp = rec.scene[i]
        if stamp<=compare.last:
            continue
        obs = frame['observations']
        result = compare.step(stamp,obs,feed.at(stamp),rec.lenses[0])
        yield i,stamp-rec.scene[0],obs,result


def trial(rec,observations,scenario):
    rows = reference(rec,scenario)
    counts = Counter()
    alarms = []
    seen_before = False
    first = None
    for i,t,obs,result in replay(rec,observations,rows):
        links = [item for item in result if item['report_id']]
        if not links:
            counts['no_association' if obs else 'no_track']+=1
            continue
        status = links[0]['status']
        counts[status]+=1
        if first is None:
            first = round(t,3)
        if 5<=t<5.8 and status=='within_angular_gate':
            seen_before=True
        if status=='angular_disagreement':
            alarms.append(t)
    # An interpolation interval can straddle the change. Report signed delay.
    during = [t-6. for t in alarms if t>=5.8]
    # Linear interpolation uses a future endpoint. A decision is not available any
    # earlier than the bracket's second packet, even if its frame was captured earlier.
    available = None
    if during:
        end = next(row['t'] for row in rows if row['t']>=rec.scene[0]+6.+min(during)-1e-8)
        available = round(end-rec.scene[0]-6.,3)
    return dict(clip=rec.path.parent.name,scenario=scenario,frames=sum(counts.values()),
                lock_s=first,acquired_before_change=seen_before,alerts=len(alarms),
                pre_alert_frames=sum(t<5.8 for t in alarms),
                first_alert_relative_s=round(min(during),3) if during else None,
                first_bracket_relative_s=available,
                **{k:counts[k] for k in ('within_angular_gate','pending','missing_report',
                                         'no_track','no_association')})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',default='checked')
    args = parser.parse_args()
    out = WORK/args.name
    results = []
    with (out/'summary.csv').open(encoding='utf8') as f:
        for item in csv.DictReader(f):
            key = item['clip'].replace('/','_')
            rec = Recording(STORE/item['clip'])
            observations = read(out/(key+'.json'))
            with (out/(key+'.jsonl')).open('w',encoding='utf8') as dst:
                for row in reference(rec,'nominal'):
                    print(json.dumps(row,allow_nan=False),file=dst)
            for scenario in ('nominal','lateral','radial','gap'):
                results.append(trial(rec,observations,scenario))
    table(out/'challenge.csv',results)


if __name__=='__main__':
    main()
