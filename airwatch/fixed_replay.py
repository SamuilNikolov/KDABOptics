"""Independent replay on three ray-aligned views of each development Diamond clip."""
import argparse
from pathlib import Path
from time import perf_counter

import cv2

from .detail_loss import CONFIG,NETWORKS,ROOT,Network,Analyzer,timing
from .fixed_views import MODES,inventory,virtual,sample
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import commit,verified
from .recordings import read
from .score import table
from .weather_campaign import lock
from .weather_fleet import verify_clock


def plan():
    return dict(modes=list(MODES),config=CONFIG,weights={n:digest(ROOT/n) for n in NETWORKS},
                sources={n:digest(Path(__file__).with_name(n+'.py')) for n in
                         ('fixed_views','fixed_replay','detail_loss','run','infer','shape','images',
                          'recordings','geometry','recheck','release','refine','material_trials')},
                backend='cpu',opencv=cv2.__version__,threads=1,decoder_threads=1)


def identity(token,mode,actor,phase,coat,rec):
    source = {k:digest(rec.path/k) for k in ('Live.mp4','trial.json','timestamps.csv','film.json')}
    return dict(plan=token,mode=mode,actor=actor,phase=phase,coat=coat,source=source)


def simulate(rec,transform,engine):
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        start = perf_counter()
        view = sample(rec.crop(image),transform)
        middle = perf_counter()
        data = engine.step({0:view},t)
        end = perf_counter()
        frames.append(dict(frame=i,t=t,observations=data,filter_ms=1000*(middle-start),
                           compute_ms=1000*(end-middle)))
    verify_clock(rec.scene,frames)
    return frames


def run(folder):
    spec = plan()
    token = identifier(spec)
    if folder.exists():
        if (folder/'complete.json').exists() or read(folder/'plan.json')!=spec:
            raise ValueError('completed experiment or changed settings')
    else:
        folder.mkdir()
        write_once(folder/'plan.json',spec)
    cv2.setNumThreads(1)
    net = Network(ROOT/NETWORKS[0],backend='cpu')
    seg,head,mask,second = [ROOT/k for k in NETWORKS[1:]]
    times,records = [],{}
    sources = {}
    for j,(actor,phase,coat,rec) in enumerate(inventory()):
        for mode in MODES[j%3:]+MODES[:j%3]:
            key = identity(token,mode,actor,phase,coat,rec)
            if sources.setdefault(rec.path,key['source'])!=key['source']:
                raise ValueError('source changed during comparison')
            path = folder/f'{actor}_{phase}_{coat}_{mode}.json'
            alt,H,bound = virtual(rec,mode)
            if not path.exists():
                engine = Analyzer(alt.lenses,net,segment=seg,outline=head,pair=(mask,second),**CONFIG)
                frames = simulate(rec,H,engine)
                del engine
                commit(path,dict(identity=key,frames=frames))
            data,checksum = verified(path,key)
            verify_clock(rec.scene,data)
            records[path.name] = checksum
            stats = timing(data)
            times.append(dict(actor=actor,phase=phase,coat=coat,mode=mode,**stats))
            print(len(times),path.name,stats['ms95'],flush=True)
    if len(records)!=60 or plan()!=spec or any(
            digest(root/k)!=v for root,files in sources.items() for k,v in files.items()):
        raise ValueError('incomplete experiment or changed sources')
    table(folder/'timing.csv',times)
    write_once(folder/'complete.json',dict(plan=token,records=records,timing=digest(folder/'timing.csv')))
    print('Done',flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('use a local experiment name')
    with lock('fixed_views.lock'):
        run(ROOT/a.name)
