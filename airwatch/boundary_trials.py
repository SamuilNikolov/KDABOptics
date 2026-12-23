"""Fresh 1 Hz replay comparing the same directions with and without the boundary test."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

from flight import Fleet
from .freshness import Camera
from .freshness_trials import draw,clips,timeline
from .sparse_boundary import BoundaryCheck
from .sparse_trials import histories
from .support_trials import PROFILES,CASES,assess


def trial(scene,packets,repeats):
    camera = Camera()
    tracks = {k:BoundaryCheck() for k in CASES}
    all_rows = {k:[] for k in CASES}
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    for now,i in timeline(scene,packets,repeats,1):
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        f,points = packets[i]
        for k,m in tracks.items():
            row = m.push(replace(f,point=points[k]),camera,now)
            row['direction_checks'] = [x for x in row['direction_checks'] if x['count']==3]
            all_rows[k].append((float(scene[7][i]),row))
    out = {}
    for k,records in all_rows.items():
        evidence = assess(scene,records)
        margins = [c['abrupt'] for _,r in records if r['decision_s']<=scene[2][0]['t']+16
                   for c in r['direction_checks']]
        out[k] = [e+[v] for e,v in zip(evidence,margins,strict=True)]
    return out


def run(folder,dest):
    fleet = Fleet()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in range(384,392):
            for name in sorted(clips()):
                scene = draw(name,seed,folder,fleet)
                for p,packets,repeats,_ in histories(scene,name,seed):
                    if p in PROFILES:
                        rec = dict(clip=name,seed=seed,profile=p,data=trial(scene,packets,repeats))
                        stream.write(json.dumps(rec,separators=(',',':'),allow_nan=False)+'\n')
            print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    args = p.parse_args()
    run(args.folder,args.dest)
