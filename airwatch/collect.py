"""Collect simulated runway training examples without online imagery or external telemetry."""
import argparse
from .images import extract, Sweep
from .recordings import MODELS, STORE, WORK, Recording, evaluation_labels, read
import cv2
import numpy as np


def render(finish=False):
    from overnight import run_trial
    flags = ('--offline --seconds 700 --preset scattered --fill 2.25 --compensation .33 --fog .002 '
             '--active 1 --film-eye 0 --ordered --prime --parallel-film --duration 18 --detail '
             '--edge 1280 --cube 1024 --grid 2 --cap 60 --hz 40 --low-lag --dense --fleet-aa '
             '--compact --fan-finish').split()
    if finish:
        flags += ('--contact --solar --integrated-sun --finish --temporal 3 --shutter-ms 2 '
                  '--sample-sync 1 --electrons 27000 --psf .4 --falloff .38 --fringe .2').split()
    hours = ('16.2','20.8') if finish else ('19','21.5')
    for kind, hour in zip(('departure','landing'),hours):
        run_trial([('LocalSurface_' if finish else 'LocalTrain_')+kind, '--program',kind,
                   '--hour',hour,*flags], scheduled=False)


def examples(path, seed):
    req = read(path.parent / 'request.json')
    if req['offline'] is not True or read(path / 'trial.json')['progress'] is not None:
        raise ValueError('training requires a local-only recording')
    rec = Recording(path)
    truth = evaluation_labels(rec)
    label = MODELS.index(truth['model'])+1
    rng = np.random.default_rng(seed)
    sweep = Sweep()
    xx, yy = [], []
    for i, frame in rec.frames(2):
        if i and rec.times[i] <= rec.times[i-2]:
            continue
        planes = sweep.update(rec.crop(frame), rec.times[i])
        if planes is None or not truth['visible'][i]:
            continue
        center, extent = truth['center'][i], truth['size'][i]
        scale = truth['scale'][i]
        points = sweep.peaks(planes[1])
        # Several scales and aspect-neutral offsets. Never provide intrinsics, position,
        # replay time or sensor identity to the classifier.
        for j in range(4):
            width = scale*np.exp(rng.uniform(-.39,.48))
            offset = rng.uniform(-1,1,2)*[.18,.095]*scale
            if j==0 and points:
                near = min(points,key=lambda pt:np.linalg.norm(pt-center))
                if np.linalg.norm((near-center)*[1,2])<.23*scale:
                    offset = near-center
            p = center+offset
            angle = rng.uniform(-9,9) if j else 0.
            patch = extract(planes,*p,width,angle)
            a = np.radians(angle)
            rot = np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
            anchor = (rot @ (truth['anchor'][i]-p))/width
            shift = -(rot @ offset)/width
            target = [label,*list(shift*8),*list(anchor*6),np.log(scale/width)*4,
                      np.log(extent[1]/scale*4)*2,truth['aspect'][i]/12,
                      (truth['state'][i,4]-3)/6,(truth['state'][i,5]-angle)/7]
            xx.append(patch)
            yy.append(target)
        # Background plus deliberately mis-scaled and off-centre proposals.
        for j in range(4):
            width = scale*np.exp(rng.uniform(-.4,.4))
            if j==0:
                p = center+rng.normal(size=2)*scale*.035
                width = scale*rng.choice([.39,.47,2.35,2.8])
            elif j==1:
                p = center+rng.choice([-1,1],2)*rng.uniform([.31,.08],[.55,.27])*scale
            elif j==2 and points:
                p = np.asarray(points[-1])
                if np.linalg.norm((p-center)*[1,2]) < .6*scale:
                    continue
                width = rng.choice([64,96,144,216,324])
            else:
                p = rng.uniform([0,0],[rec.lenses[0].w,rec.lenses[0].h])
                if np.linalg.norm((p-center)*[1,2]) < scale:
                    continue
            xx.append(extract(planes,*p,width))
            yy.append([0]*10)
    return np.array(xx,dtype=np.float16), np.array(yy,dtype=np.float32)


def collect(finish=False):
    cv2.setNumThreads(1)
    WORK.mkdir(parents=True,exist_ok=True)
    for j,kind in enumerate(('departure','landing')):
        run = STORE / (('LocalSurface_' if finish else 'LocalTrain_')+kind)
        shots = sorted(run.glob('*/Live.mp4'))
        if len(shots)!=5 or read(run/'state.json')['stage']!='complete':
            raise RuntimeError(f'Incomplete training pass in {run}')
        for i,video in enumerate(shots):
            x,y = examples(video.parent,4421+10*j+i+100*int(finish))
            np.savez(WORK/(('surface_' if finish else '')+video.parent.name+'.npz'),x=x,y=y)
            print(video.parent.name,len(x),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--render', action='store_true', help='Run two local offscreen UE captures first')
    parser.add_argument('--surface', action='store_true')
    args = parser.parse_args()
    if args.render:
        render(args.surface)
    collect(args.surface)
