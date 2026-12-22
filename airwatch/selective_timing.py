"""Paired CPU comparison with track-level checks for a selective second silhouette."""
import argparse
from collections import Counter

import cv2

from .fallback_timing import make,replay,summarize
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .motion_delta import check_tracks
from .motion_vote import screen
from .recordings import Recording,read
from .score import table
from .sensor_delta import config
from .sweep_delta import validate
from .track_audit import audit
from .weather_data import ROOT

POLICIES = ('interior','selective')


def evaluate(outputs,short,long,rec,policies=POLICIES):
    cases = screen(short,long,rec.lenses[0])
    events = {}
    for batches,policy in zip(outputs,policies,strict=True):
        frames = [dict(frame=i,t=f['t'],observations=batch)
                  for i,(f,batch) in enumerate(zip(short,batches,strict=True))]
        check_tracks(short,frames)
        events[policy] = {(f['frame'],o['track']):(o['visual_model'],o['metric'] is not None)
                          for f in frames for o in f['observations']}
        if events[policy].keys()!=cases.keys():
            raise ValueError('changed tracks')
    if events['interior']!={k:v['interior'] for k,v in cases.items()}:
        raise ValueError('control replay does not reproduce the full second branch')
    _,links = audit(rec.path,short)
    report = {}
    for policy in policies:
        counter = Counter()
        for r in links:
            key = r['frame'],r['track']
            label,metric = events[policy][key]
            before = events['interior'][key][0]
            if label!=before:
                counter['gained' if before is None else 'lost' if label is None else 'changed'] += 1
            role = r['match']
            if label:
                counter[role+'_calls'] += 1
                if r['reference'] is not None:
                    counter[role+('_correct' if label==r['reference'] else '_wrong')] += 1
            counter['metrics'] += int(metric)
        report[policy] = {k:counter[k] for k in ('target_correct','target_wrong','secondary_correct',
                          'secondary_wrong','edge_calls','duplicate_calls','unexplained_calls',
                          'metrics','gained','lost','changed')}
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--actor',choices=AIRFRAMES,default='DA42')
    p.add_argument('--phase',choices=PASSES,default='landing')
    p.add_argument('--coat',choices=COATS,default='blue')
    p.add_argument('--demand',action='store_true',help='run the second silhouette only for unresolved interior candidates')
    a = p.parse_args()
    out = ROOT/a.name
    if not a.name.isidentifier() or out.exists():
        p.error('choose a new local output')
    cv2.setNumThreads(2)
    short,long = ROOT/'SlowSearchHD811',ROOT/'SlowHD811'
    key = (a.actor,a.phase,a.coat)
    validate(config(long,*key[:2]),config(short,*key[:2]),'outline')
    rec = Recording(verify(setup(*key,1,True,1920)))
    left,right = [read(d/('_'.join(key)+'.json')) for d in (short,long)]
    policies = ('interior','demand') if a.demand else POLICIES
    engines = make(rec.lenses,read(short/'params.json'),policies)
    outputs,timing = replay(rec,engines,[r['t'] for r in left])
    quality = evaluate(outputs,left,right,rec,policies)
    reports = [dict(actor=a.actor,phase=a.phase,coat=a.coat,backup_samples=e.backup_samples,
                    **r,**quality[r['policy']]) for e,r in
               zip(engines,summarize(timing,outputs,policies=policies),strict=True)]
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',reports)
    table(out/'timing.csv',timing)
    for row in reports:
        print(row)


if __name__=='__main__':
    main()
