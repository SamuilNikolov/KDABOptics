"""Build an oracle-crop classification benchmark from local-only UE recordings."""
import cv2
import numpy as np
from .recordings import WORK, STORE, MODELS, read, Recording, evaluation_labels
from .images import Sweep, W, H


def samples(path):
    if read(path.parent/'request.json')['offline'] is not True or read(path/'trial.json')['progress'] is not None:
        raise ValueError('study requires offline renders')
    rec = Recording(path)
    gt = evaluation_labels(rec)
    label = MODELS.index(gt['model'])
    sweep = Sweep()
    last = -np.inf
    for i,frame in rec.frames(3):
        t = rec.times[i]
        if sweep.history and t<=sweep.history[-1][0]:
            continue
        planes = sweep.update(rec.crop(frame),t)
        if planes is None or t-last<.19 or not gt['visible'][i]:
            continue
        # Normalize by projected box width only. Never use the type-specific known wingspan.
        x,y = gt['center'][i]
        s = gt['size'][i,0]/64.
        mat = np.array([[s,0,x-(W-1)*s/2],[0,s,y-(H-1)*s/2]],'f')
        roi = np.stack([cv2.warpAffine(p,mat,(W,H),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                                      borderMode=cv2.BORDER_REPLICATE) for p in planes])
        yield roi,label,t
        last = t


def build():
    cv2.setNumThreads(1)
    WORK.mkdir(parents=True,exist_ok=True)
    rows = []
    for group in ('LocalTrain','LocalSurface'):
        for maneuver in ('departure','landing'):
            clips = sorted((STORE/(group+'_'+maneuver)).glob('*/Live.mp4'))
            if len(clips)!=5:
                raise FileNotFoundError('record both local campaigns first')
            for path in clips:
                clip = path.parent.parent.name+'/'+path.parent.name
                data = list(samples(path.parent))
                if not data:
                    raise ValueError(clip)
                rows.extend((x,y,t,clip,maneuver,group) for x,y,t in data)
                print(clip,len(data),flush=True)
    np.savez(WORK/'study.npz',**{k:np.array(v) for k,v in zip(('x','y','time','clip','maneuver','group'),zip(*rows))})


if __name__=='__main__':
    build()
