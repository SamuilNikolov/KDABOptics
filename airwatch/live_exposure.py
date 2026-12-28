"""Audit a cohort of live captures for fragmentation, exposure and processing load."""
import argparse
import csv
import json
from pathlib import Path

from .fragment_guard import withheld
from .live_group_audit import replay,score
from .live_pair import assess
from .stage_timer import average


def evaluate(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete live trial')
    shot,sky,take=base.name.split('_')
    data=json.loads((base/'live.json').read_text())
    report=data['summary']
    if ((report['shot'],report['sky'])!=(shot,sky)
            or any(report[k]!=v for k,v in assess(data['timing']).items())
            or [r['slot'] for r in data['samples']]!=[r[0] for r in data['timing']]):
        raise ValueError('inconsistent trial')
    group,traces=replay(data)
    stops=withheld(group)
    audit=list(score(shot,sky,take,data,group,traces))
    for key,r in zip(group.tracks,audit if group.tracks else [],strict=True):
        r['lock']=group.tracks[key].lock_slot
        for policy,decisions in stops.items():
            boundary=decisions.get(key)
            r[policy+'_slot']=boundary
            remaining=[v for s,v in traces[key].items() if boundary is None or s<boundary]
            r[policy+'_kept']=sum(v['prediction'] is not None for v in remaining)
            r[policy+'_labels']=sum(v['label'] is not None for v in remaining)
    if not group.tracks:
        audit[0].update(lock=None,image_slot=None,image_kept=0,image_labels=0,
                        stereo_slot=None,stereo_kept=0,stereo_labels=0)
    profile=None
    if data['samples'][0].get('stages'):
        fields=('shot','sky','profile','ev_shift','edge','cube','frames','output_hz',
                'work_p95_ms','total_p95_ms','late_100')
        profile=dict(take=take,**{k:report[k] for k in fields},**average(data))
    return audit,profile


def save(path,rows):
    with path.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    if len(set(b.name for b in args.trials))!=len(args.trials):
        p.error('duplicate trial')
    results=[evaluate(path) for path in args.trials]
    save(args.folder/'live_fragments.csv',[r for rows,_ in results for r in rows])
    profiles=[r for _,r in results if r is not None]
    if profiles:
        save(args.folder/'live_stages.csv',profiles)
