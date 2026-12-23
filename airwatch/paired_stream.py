"""Local JSONL comparison for two independently time-stamped observations of one target."""
import argparse
import json
from math import isfinite
from pathlib import Path
import sys

from .paired_bearings import Bearing,compare,locate


def optical(a,b,epoch,speed,max_elapsed):
    """The time epoch sets only the motion allowance. No reported state enters the cones."""
    if (not all(isfinite(x) for x in (epoch,speed,max_elapsed)) or speed<0. or max_elapsed<0.
            or not all(isinstance(x['camera'],str) and x['camera'].strip() for x in (a,b))
            or a['camera']==b['camera']):
        raise ValueError('expected distinct sensors and finite time and motion limits')
    if any(not isfinite(row['t']) or not 0.<=row['clock_s']<float('inf')
           or not 0.<=row['radius_m']<float('inf') for row in (a,b)):
        raise ValueError('invalid optical observation time or allowance')
    ages = [abs(obs['t']-epoch)+obs['clock_s'] for obs in (a,b)]
    if max(ages)>max_elapsed+1.e-10:
        return dict(status='stale'),ages
    cameras = [Bearing(obs['eye_enu'],obs['ray_enu'],obs['angle_deg'],obs['radius_m']+speed*age)
               for obs,age in zip((a,b),ages,strict=True)]
    return locate(*cameras),ages


def stream(events,speed,max_elapsed):
    for event in events:
        a,b = event['observations']
        label = event['track']
        if not isinstance(label,str) or not label.strip():
            raise ValueError('expected independent optical track label')
        loc,ages = optical(a,b,event['t'],speed,max_elapsed)
        out = dict(t=event['t'],track=label,cameras=[a['camera'],b['camera']],ages_s=ages,
                   speed_limit_mps=speed,location=loc)
        if 'report' in event and loc['status']!='stale':
            r = event['report']
            out['difference'] = compare(loc,r['position_enu'],r['radius_m'])
        yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--speed-limit-mps',type=float,required=True)
    p.add_argument('--max-age-s',type=float,required=True)
    args = p.parse_args()
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for row in stream((json.loads(line) for line in src if line.strip()),args.speed_limit_mps,args.max_age_s):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
