"""Offline local-only development patches. Reserve footage never enters this module."""
from pathlib import Path
import cv2
import numpy as np

from .recordings import STORE, WORK, Recording, MODELS, read, evaluation_labels
from .images import Sweep
from .masks import masks
from .refine import patch

ROOT = WORK/'weather'
TRAIN = ('LocalTrain','LocalSurface','WX_Dry','WX_Rain','WX_Showers')
VALIDATION = ('WX_Heavy',)
TEST = ('WX_ReserveLight','WX_ReserveSquall')
MODES = ('departure','landing')


def clips(group,mode):
    if group not in TRAIN+VALIDATION or mode not in MODES:
        raise ValueError('only development conditions may be cached')
    directory = STORE/(group+'_'+mode)
    meta = read(directory/'request.json')
    if meta['offline'] is not True or read(directory/'state.json')['stage']!='complete':
        raise ValueError('local completed runs only')
    paths = sorted(directory.glob('*/Live.mp4'))
    if len(paths)!=len(MODELS):
        raise ValueError('incomplete capture')
    return [p.parent for p in paths]


def cache(path,dest,seed):
    if read(path.parent/'request.json')['offline'] is not True or read(path/'trial.json')['progress'] is not None:
        raise ValueError('offline capture required')
    if path.parent.name not in {g+'_'+m for g in TRAIN+VALIDATION for m in MODES}:
        raise ValueError('unexpected data split')
    rec = Recording(path)
    lens = rec.lenses[0]
    gt = evaluation_labels(rec)
    name = gt['model']
    rnd = np.random.default_rng(seed)
    sweep = Sweep()
    last = -np.inf
    samples = []
    for i,frame in rec.frames(2):
        stamp = rec.times[i]
        if sweep.history and stamp<=sweep.history[-1][0]:
            continue
        planes = sweep.update(rec.crop(frame),stamp)
        if planes is None or stamp-last<.125 or not gt['visible'][i]:
            continue
        center = gt['center'][i]
        width = gt['size'][i,0]
        mask = masks(name,lens,gt['state'][i],center,width)
        # Extra area allows detector training with off-centre candidates. The central
        # 96 x 56 pixels still correspond exactly to the projected mask.
        scale = width/64
        mat = np.array([[scale,0,center[0]-95.5*scale],[0,scale,center[1]-55.5*scale]],'f')
        roi = np.stack([cv2.warpAffine(p,mat,(192,112),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                                       borderMode=cv2.BORDER_REPLICATE) for p in planes])
        locations = [p for p in sweep.peaks(planes[1],8)
                     if np.linalg.norm((p-center)*[1.,2.])>width*1.7]
        if locations and rnd.random()<.65:
            bg = locations[rnd.integers(len(locations))]
        else:
            bg = rnd.uniform([0,0],[lens.w,lens.h])
            if np.linalg.norm((bg-center)*[1.,2.])<width*1.45:
                bg[0] = (bg[0]+lens.w/2)%lens.w
        bgwidth = float(rnd.choice([48,64,96,144,216]))
        neg = np.stack([patch(p,*bg,bgwidth) for p in planes])
        params = np.array([*(gt['anchor'][i]-center)/width,gt['scale'][i]/width,gt['size'][i,1]/width,
                           gt['aspect'][i],*gt['state'][i,4:6],width],'f')
        samples.append((roi,mask,neg,params,stamp,i))
        last=stamp
    if len(samples)<65:
        raise ValueError('insufficient examples '+str(path))
    data = {k:np.stack(a) for k,a in zip(('raw','mask','negative','params','t','frame'),zip(*samples))}
    if not np.isfinite(data['params']).all() or np.min(data['mask'][:,0].sum((1,2)))<100:
        raise ValueError('invalid projection')
    dest.parent.mkdir(exist_ok=True,parents=True)
    temp = dest.with_suffix('.pending.npz')
    np.savez(temp,**data,label=MODELS.index(name),source=path.parent.name+'/'+path.name)
    temp.replace(dest)
    print(path.parent.name,path.name,len(samples),flush=True)


def prepare(group,mode):
    cv2.setNumThreads(1)
    for n,path in enumerate(clips(group,mode)):
        dest = ROOT/'patches'/path.parent.name/(path.name+'.npz')
        if not dest.exists():
            seed = 701+100*(TRAIN+VALIDATION).index(group)+10*MODES.index(mode)+n
            cache(path,dest,seed)


def load(groups=TRAIN, modes=MODES):
    rows = []
    for group in groups:
        for mode in modes:
            paths = clips(group,mode)
            targets = []
            for path in paths:
                with np.load(ROOT/'patches'/path.parent.name/(path.name+'.npz'),allow_pickle=False) as data:
                    if data['source'].item()!=path.parent.name+'/'+path.name:
                        raise ValueError('cache provenance')
                    label = int(data['label'])
                    targets.append(label)
                    n = len(data['t'])
                    rows.append(dict(**{k:data[k] for k in ('raw','mask','negative','params','t','frame')},
                                     y=np.full(n,label),clip=np.full(n,data['source'].item())))
            if sorted(targets)!=list(range(len(MODELS))):
                raise ValueError('expected each model once')
    return {k:np.concatenate([row[k] for row in rows]) for k in rows[0]}


if __name__=='__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('group',choices=TRAIN+VALIDATION)
    p.add_argument('mode',choices=MODES)
    args = p.parse_args()
    prepare(args.group,args.mode)
