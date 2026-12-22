"""Audit secondary aircraft coverage inside training recordings only."""
import argparse
from functools import lru_cache
import numpy as np

from .recordings import MODELS,Recording,read,evaluation_labels
from .weather_data import TRAIN,MODES,ROOT,clips
from .score import table


@lru_cache(maxsize=len(MODELS))
def hull(name):
    from passage_fit import envelope
    return envelope(name)


def isolated(target,others):
    # Check the full reference bounding box in frame, then exclude overlaps
    # with another airframe. This cannot detect occlusion by terrain or buildings.
    valid = target['visible'] & (target['size'][:,0]>=60)
    for other in others:
        d = np.abs(target['center']-other['center'])
        touch = np.all(d<.5*(target['size']+other['size'])+3,axis=1)
        valid &= ~(other['partial'] & touch)
    return valid


def eligible(groups):
    if not groups or not set(groups)<=set(TRAIN) or len(set(groups))!=len(groups):
        raise ValueError('use unique training groups only')
    from flight import Fleet
    for group in groups:
        for mode in MODES:
            for path in clips(group,mode):
                trial = read(path/'trial.json')
                if trial['progress'] is not None or read(path.parent/'request.json')['offline'] is not True:
                    raise ValueError('expected offline training capture')
                rec = Recording(path)
                fleet = Fleet().at(rec.scene)
                gt = {k:evaluation_labels(rec,actor=k,fleet=fleet,hull=hull(k)) for k in MODELS}
                candidates = {}
                for name,target in gt.items():
                    if name==trial['actor']:
                        continue
                    mask = isolated(target,[v for k,v in gt.items() if k!=name])
                    candidates[name] = target,mask
                yield rec,trial['actor'],candidates


def survey(groups):
    out = []
    for rec,subject,candidates in eligible(groups):
        for name,(target,mask) in candidates.items():
            chosen = []
            last = -np.inf
            for i in range(0,len(mask),2):
                if mask[i] and rec.times[i]-rec.times[0]>=.18 and rec.times[i]-last>=.125:
                    chosen.append(i)
                    last = rec.times[i]
            out.append(dict(clip=rec.path.parent.name+'/'+rec.path.name,primary=subject,secondary=name,
                            in_frame=int(target['visible'].sum()),isolated=int(mask.sum()),sampled=len(chosen),
                            median_aspect_deg=round(float(np.median(abs(target['aspect'][chosen]))),2)
                            if chosen else None))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--groups',choices=TRAIN,nargs='+',default=TRAIN)
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('use a local experiment name')
    rows = survey(a.groups)
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'coverage.csv',rows)
    for model in MODELS:
        print(model,sum(r['sampled'] for r in rows if r['secondary']==model),'candidate exposures')


if __name__=='__main__':
    main()
