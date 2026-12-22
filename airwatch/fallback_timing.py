"""Compare short outlines with shared-detection dual outlines on identical decoded frames."""
import argparse
from hashlib import sha256
from time import perf_counter

import cv2
import numpy as np

from .infer import Network
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .motion_vote import screen
from .recordings import Recording,read
from .run import Analyzer
from .score import table
from .sensor_delta import config
from .sweep_delta import validate
from .weather_data import ROOT


def make(lenses,params,policies=('short','interior')):
    if any(k not in ('short','interior','selective','demand') for k in policies):
        raise ValueError('unknown fallback policy')
    paths = [ROOT/k for k in ('Robust811/detail.onnx','Edge811/mask.onnx','TrafficMix811/outline.onnx',
                              'Standard811/mask.onnx','Standard811/outline.onnx')]
    for path,spec in zip(paths,[params['weights'],params['segment'],params['outline'],*params['pair']],strict=True):
        if sha256(path.read_bytes()).hexdigest()!=spec['sha256']:
            raise ValueError('unexpected model')
    net = Network(paths[0],backend='cpu')
    return [Analyzer(lenses,net,segment=paths[1],outline=paths[2],pair=paths[3:],history_s=6.,
                     sweep='slow_search',crop_mode='polarity',reference_gates=True,recheck=True,
                     clutter_check=True,startup_margin=True,retain=True,sustain=True,
                     release_policy='half_rate',outline_coverage=.5,min_msl_m=0.,frame_margin=.1,
                     residual_fallback=policy=='interior',selective_fallback=policy=='selective',
                     demand_fallback=policy=='demand')
            for policy in policies]


def replay(rec,engines,clock):
    output = [[],[]]
    timings = []
    for i,frame in rec.frames(decoder_threads=1):
        t = clock[i]
        if abs(t-rec.scene[i])>1.1e-8:
            raise ValueError('scene clock mismatch')
        images = {0:rec.crop(frame)}
        order = (0,1) if i%2==0 else (1,0)
        row = dict(frame=i,first=order[0])
        for j in order:
            start = perf_counter()
            obs = engines[j].step(images,t)
            row['ms'+str(j)] = (perf_counter()-start)*1000
            output[j].append(obs)
        timings.append(row)
    if len(timings)!=len(clock):
        raise ValueError('incomplete recording')
    return output,timings


def check(outputs,cases):
    for observations,policy in zip(outputs,('short','interior'),strict=True):
        found = {}
        for i,obs in enumerate(observations):
            for o in obs:
                key = i,o['track']
                if key in found:
                    raise ValueError('duplicate track ID')
                found[key] = o['visual_model'],o['metric'] is not None
        if found!={k:v[policy] for k,v in cases.items()}:
            raise ValueError('runtime and saved decisions differ for '+policy)


def summarize(timings,outputs,warmup=30,policies=('short','interior')):
    if len(timings)<=warmup or not all(len(o)==len(timings) for o in outputs):
        raise ValueError('inconsistent replay or warmup')
    for j,policy in enumerate(policies):
        x = np.array([r['ms'+str(j)] for r in timings[warmup:]])
        all_obs = [o for obs in outputs[j] for o in obs]
        yield dict(policy=policy,frames=len(timings),warmup=warmup,timed=len(x),
                   ms50=round(float(np.median(x)),3),ms95=round(float(np.percentile(x,95)),3),
                   total_ms=round(float(x.sum()),3),over_budget=int((x>1000/30).sum()),
                   observations=len(all_obs),calls=sum(bool(o['visual_model']) for o in all_obs),
                   fallback=sum(bool(o.get('residual_fallback')) for o in all_obs))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--actor',choices=AIRFRAMES,default='DA42')
    p.add_argument('--phase',choices=PASSES,default='landing')
    p.add_argument('--coat',choices=COATS,default='blue')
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
    outputs,timing = replay(rec,make(rec.lenses,read(short/'params.json')),[r['t'] for r in left])
    check(outputs,screen(left,right,rec.lenses[0]))
    results = [dict(actor=a.actor,phase=a.phase,coat=a.coat,**r) for r in summarize(timing,outputs)]
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',results)
    table(out/'timing.csv',timing)
    for row in results:
        print(row)


if __name__=='__main__':
    main()
