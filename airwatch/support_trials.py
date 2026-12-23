"""Fresh simulated histories for direction support. No pilot selections."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

from flight import Fleet
from .freshness import Camera
from .freshness_trials import draw,clips,score,timeline,ONSET
from .sparse_trials import histories
from .sparse_support import DirectionCheck

PROFILES = ('late','late100','late050','jitter100','speed_bias','noisy100','wrong100','outside')
CASES = ('clean','forward25','back25','side25','forward50','back50')


def assess(scene,rows):
    start = scene[2][0]['t']+ONSET
    out = []
    for index,(snapshot,r) in enumerate(rows):
        if r['decision_s']>start+9.:
            continue
        for h in r['direction_checks']:
            # The original tape's target labels are used only for retrospective verification.
            check = score(scene,[dict(r,t=max(snapshot,start),alert=True)],'clean',0)
            jump_snapshot = rows[index-h['count']+2][0]
            out.append([h['count'],round(h['support_m'],5),round(h['signed_step_m'],5),
                        round(r['decision_s']-start,5),int(jump_snapshot<start),check['identity']])
    return out


def run_scene(scene,packets,repeats):
    monitors = {k:DirectionCheck() for k in CASES}
    rows = {k:[] for k in CASES}
    camera = Camera()
    inputs = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    for now,i in timeline(scene,packets,repeats,1):
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        fix,states = packets[i]
        for k,agent in monitors.items():
            row = agent.push(replace(fix,point=states[k]),camera,now)
            rows[k].append((float(scene[7][i]),row))
    return {k:assess(scene,events) for k,events in rows.items()}


def run(folder,dest):
    fleet = Fleet()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in range(256,264):
            for name in sorted(clips()):
                scene = draw(name,seed,folder,fleet)
                for p,packets,repeats,_ in histories(scene,name,seed):
                    if p not in PROFILES:
                        continue
                    record = dict(clip=name,seed=seed,profile=p,data=run_scene(scene,packets,repeats))
                    stream.write(json.dumps(record,separators=(',',':'),allow_nan=False)+'\n')
            print(seed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('dest',type=Path)
    a = parser.parse_args()
    run(a.folder,a.dest)
