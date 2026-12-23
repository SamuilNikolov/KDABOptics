"""Local 1 Hz example of indistinguishable hidden age and displacement."""
import argparse
import json
from math import hypot
from pathlib import Path

from sitegeo import llh
from .sparse_boundary import reader

CASES = ('stale','shift','timed_stale','timed_shift')


def events(case):
    if case not in CASES:
        raise ValueError('unknown case')
    data = []
    for i in range(331):
        t = i/30.
        x = (t-5.)*50.
        norm = hypot(x,1000.)
        observation = dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[x/norm,1000./norm,0.])
        data.append(dict(kind='frame',arrival_s=t+.02,data=dict(t=t,observations=[observation])))
    for i in range(1,11):
        age = .5 if i>=5 and case.endswith('stale') else 0.
        jump = -25. if i>=5 and case.endswith('shift') else 0.
        point = [(i-age-5.)*50.+jump,1000.,0.]
        lon,lat,h = llh(point).tolist()
        payload = dict(id='DEMO',t=i,lon=lon,lat=lat,h=h,velocity_enu_mps=[50.,0.,0.])
        if case.startswith('timed_'):
            payload.update(position_t=i-age,age_uncertainty_s=.1)
        lag = .35 if i%2 else .7
        data.append(dict(kind='report',arrival_s=i+lag,data=payload))
        data.append(dict(kind='tick',arrival_s=i+lag+.06))
    return sorted(data,key=lambda e:(e['arrival_s'],e['kind']=='tick'))


def summary(case):
    rows = list(reader('DEMO').run(events(case)))
    first = next(r for r in rows if r['t']>=5.5)
    joint = [r for r in rows if any(h['joint'] for h in r['direction_checks'])]
    return dict(case=case,interval_m=[round(x,2) for x in first['motion']['timing_interval_m']],
                velocity_indication=any(r['motion'] and r['motion']['flag'] for r in rows),
                camera_supported=bool(joint),
                first_supported_delay_s=round(joint[0]['decision_s']-5.,2) if joint else None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=CASES)
    parser.add_argument('--export',type=Path)
    a = parser.parse_args()
    if a.export:
        if not a.case:
            parser.error('choose one case to export')
        with a.export.open('x',encoding='utf8',newline='\n') as f:
            for item in events(a.case):
                f.write(json.dumps(item,allow_nan=False)+'\n')
    for case in [a.case] if a.case else CASES:
        print(json.dumps(summary(case)))
