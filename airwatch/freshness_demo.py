"""Replay included synthetic observations at one distinct fix per second through a cache."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from .freshness import Stream

SAMPLES = Path(__file__).resolve().parents[1]/'docs/examples/synthetic_tracks'


def sample(name):
    manifest = json.loads((SAMPLES/'manifest.json').read_text(encoding='utf8'))[name]
    data = (SAMPLES/(name+'.jsonl')).read_bytes().replace(b'\r\n',b'\n')
    if sha256(data).hexdigest()!=manifest['lf_sha256'] or manifest['kind']!='synthetic':
        raise ValueError('changed synthetic observations')
    events = [json.loads(line) for line in data.splitlines()]
    reports = sorted((x['data'] for x in events if x['kind']=='report'),key=lambda r:r['t'])
    events = [x for x in events if x['kind']!='report']
    if len(reports)!=80:
        raise ValueError('expected the 16-second example')
    for i,row in enumerate(reports[::5]):
        if i in (3,9):
            continue
        lag = (.32,1.12,.72,.48)[i%4]
        t = row['t']
        for wait in (lag,lag+.4):
            events.append(dict(kind='report',arrival_s=t+wait,
                               data=dict(row,t=t+wait-.05,position_t=t)))
    events.sort(key=lambda x:(x['arrival_s'],x['kind']=='tick'))
    return manifest['id'],events


def demo(name):
    target,events = sample(name)
    start = min(x['data']['t'] for x in events if x['kind']=='frame')
    stream = Stream(target)
    result = list(stream.run(events))
    first = next((r for r in result if r['alert']),None)
    return dict(synthetic=True,clip=name,target=target,scheduled=16,withheld=2,
                released=len(result),repeats_rejected=stream.counts['old_or_repeat'],
                first_decision_s=round(first['decision_s']-start,3) if first else None,
                first_right_up_m=[round(x,2) for x in first['right_up_m']] if first else None,
                first_magnitude_interval_m=[round(x,2) for x in first['magnitude_interval_m']] if first else None)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--clip',choices=('heavy','squall'),default='squall')
    p.add_argument('--export',type=Path,help='new file for the mixed arrival stream')
    a = p.parse_args()
    if a.export:
        with a.export.open('x',encoding='utf8',newline='\n') as f:
            for event in sample(a.clip)[1]:
                f.write(json.dumps(event,allow_nan=False)+'\n')
    print(json.dumps(demo(a.clip),indent=2,allow_nan=False))
