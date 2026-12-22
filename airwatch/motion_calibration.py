"""Fit one motion normalization constant on unaugmented training crops only."""
import argparse
from hashlib import sha256
import json

import cv2
import numpy as np

from .recordings import MODELS
from .shape import highpass,motion_rms
from .weather_data import MODES,ROOT,TRAIN,clips


def ratios(raw):
    if raw.ndim!=4 or raw.shape[1:]!=(2,112,192) or raw.dtype!=np.uint8 or not len(raw):
        raise ValueError('expected unaugmented training patches')
    for gray,motion in raw[:,:,28:84,48:144]:
        rms = motion_rms(motion)
        if rms:
            yield rms/highpass(gray,True)[1]


def training_source(path,group,mode):
    expected = group+'_'+mode
    if group not in TRAIN or mode not in MODES or path.parent.name!=expected:
        raise ValueError('training sources only')
    source = expected+'/'+path.name
    with np.load(ROOT/'patches'/expected/(path.name+'.npz'),allow_pickle=False) as data:
        if data['source'].item()!=source:
            raise ValueError('cache provenance mismatch')
        raw = data['raw']
        values = list(ratios(raw))
        info = dict(source=source,sha256=sha256(raw.tobytes()).hexdigest(),total=len(raw),
                    nonzero=len(values),label=int(data['label']))
    return info,values


def calibrate():
    metadata,values = [],[]
    for group in TRAIN:
        for mode in MODES:
            labels = []
            for path in clips(group,mode):
                entry,ratio = training_source(path,group,mode)
                labels.append(entry['label'])
                metadata.append(entry)
                values.extend(ratio)
            if sorted(labels)!=list(range(len(MODELS))):
                raise ValueError('expected each training aircraft once')
    if not values or not np.isfinite(values).all():
        raise ValueError('no valid motion scale')
    return dict(motion_scale=float(np.median(values)),nonzero=len(values),
                total=sum(r['total'] for r in metadata),sources=metadata)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    if not a.name.isidentifier() or (ROOT/a.name).exists():
        p.error('use a fresh local name')
    cv2.setNumThreads(1)
    report = calibrate()
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    (out/'motion.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(report['motion_scale'],report['nonzero'],'of',report['total'],len(report['sources']),'training clips')
