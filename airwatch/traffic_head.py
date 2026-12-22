"""Replace a fixed share of primary outline examples with secondary training views."""
import argparse
from hashlib import sha256
import json
import shutil
import tempfile

import numpy as np

from .weather_data import ROOT,TRAIN
from .recordings import MODELS
from .weather_campaign import lock,publish


def replacement(primary,extra,rate,seed):
    """Preserve class labels, order and training steps. Never duplicate secondary samples."""
    if not 0<rate<=.5:
        raise ValueError('use a fraction between zero (exclusive) and one half')
    rng = np.random.default_rng(seed)
    dst,src = [],[]
    for aircraft in ('C172P','DA42','DA62'):
        label = MODELS.index(aircraft)
        original = np.flatnonzero(primary==label)
        pool = np.flatnonzero(extra==label)
        n = round(rate*len(original))
        if not n or n>len(pool):
            raise ValueError('insufficient training coverage for '+aircraft)
        dst.extend(rng.choice(original,n,replace=False))
        src.extend(rng.choice(pool,n,replace=False))
    return np.array(dst),np.array(src)


def extract_auxiliary(segment,seed,directory,*,polarity=False):
    from .traffic_cache import batches
    from .weather_head import cache
    # Reuse the primary transformation recipe and keep eight views of the
    # same exposure together. Only image-derived silhouettes reach the head.
    blocks = []
    for i,data in enumerate(batches()):
        take = np.isin(data['y'],[MODELS.index(k) for k in ('C172P','DA42','DA62')])
        if not take.any():
            continue
        samples = {k:data[k][take] for k in ('raw','mask','clip','y','frame')}
        dest = directory/('crop_'+str(i)+'.npz')
        cache(dest,samples,segment,seed+i,polarity=polarity)
        with np.load(dest,allow_pickle=False) as d:
            blocks.append((d['x'],d['y'],samples['clip'],samples['frame']))
    if not blocks:
        raise ValueError('no auxiliary training crops')
    return tuple(np.concatenate(xs) for xs in zip(*blocks))


def verify_control(control,meta,index=None):
    """Only the segmenter's contrast treatment may differ in the paired run."""
    if control['recipe']!=meta:
        raise ValueError('different baseline, training split or replacement fraction')
    if index is not None and index!=control['replacements']:
        raise ValueError('different secondary samples or order')


def fit(name,baseline,segment,rate,*,polarity_control=None):
    import cv2
    from .shape_train import train
    from .traffic_cache import fingerprint
    cv2.setNumThreads(1)
    root = ROOT/baseline
    model = ROOT/segment/'mask.onnx'
    original = json.loads((root/'head.json').read_text(encoding='utf8'))
    if (tuple(original['groups'])!=TRAIN or original['plain'] or original.get('hard_fraction')
            or original['segment']!=sha256(model.read_bytes()).hexdigest()):
        raise ValueError('expected the corresponding paired primary model and training split')
    recipe = {k:original[k] for k in ('segment','groups','plain','mask_seed','version')}
    key = sha256(json.dumps(recipe,sort_keys=True).encode()).hexdigest()[:16]
    if original['cache']!='groups_'+key+'.npz':
        raise ValueError('unexpected baseline cache')
    with np.load(ROOT/original['cache'],allow_pickle=False) as base:
        x,y = (None if polarity_control else base['x']),base['y']
        if any(c.split('/')[0].rsplit('_',1)[0] not in TRAIN for c in base['clips']):
            raise ValueError('non-training recording in baseline cache')
    recipe = dict(baseline=baseline,reference=original,traffic=fingerprint(),fraction=rate)
    meta = recipe
    if polarity_control:
        control_dir = ROOT/polarity_control
        control = json.loads((control_dir/'traffic.json').read_text(encoding='utf8'))
        if control['recipe']['traffic']!=recipe['traffic']:
            from .traffic_cache import verify_legacy_crops
            verify_legacy_crops(control['recipe']['traffic'])
            recipe = dict(recipe,traffic=control['recipe']['traffic'])
        verify_control(control,recipe)
        meta = dict(**meta,polarity_control=polarity_control,
                    control_digest=sha256((control_dir/'outline.onnx').read_bytes()).hexdigest())
    out = ROOT/name
    record = out/'traffic.json'
    if (out/'outline.onnx').exists():
        if not record.exists() or json.loads(record.read_text(encoding='utf8'))['recipe']!=meta:
            raise ValueError('choose a fresh experiment name')
        print('Already trained',name,flush=True)
        return
    if out.exists() and not record.exists():
        raise FileExistsError(out)
    if shutil.disk_usage(ROOT).free<10*1024**3:
        raise RuntimeError('less than 10 GiB free')
    with tempfile.TemporaryDirectory(dir=ROOT,prefix='traffic_train_') as tmp:
        from pathlib import Path
        staging = Path(tmp)
        if polarity_control:
            from .weather_head import cache
            from .weather_data import load
            data = load(TRAIN)
            if not np.array_equal(data['y'],y):
                raise ValueError('primary training order changed')
            features = staging/'polarity.npz'
            cache(features,data,model,original['mask_seed'],polarity=True)
            del data
            with np.load(features,allow_pickle=False) as aligned:
                x = aligned['x']
        aux,labels,clips,frames = extract_auxiliary(model,original['mask_seed'],staging,
                                                     polarity=bool(polarity_control))
        dst,src = replacement(y,labels,rate,original['seed'])
        if not np.array_equal(y[dst],labels[src]):
            raise ValueError('replacement class mismatch')
        x[dst] = aux[src]
        index = [dict(row=int(i),clip=str(clips[j]),frame=int(frames[j]),model=MODELS[int(labels[j])])
                 for i,j in zip(dst,src)]
        if polarity_control:
            verify_control(control,recipe,index)
        assets = staging/'features.npz'
        np.savez(assets,x=x,y=y)
        del x,aux
        print('Replaced',len(index),'of',len(y),'exposures',flush=True)
        (staging/'manifest.json').write_text(json.dumps(dict(recipe=meta,replacements=index),indent=2),
                                              encoding='utf8')
        train(True,original['epochs'],inputs_path=assets,output_path=staging/'outline.onnx',
              seed=original['seed'],consistency=original['consistency'],
              twin_weight=original['twin_weight'],width=original['width'])
        out.mkdir(exist_ok=True)
        publish(staging/'manifest.json',record)
        publish(staging/'outline.onnx',out/'outline.onnx')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('baseline')
    p.add_argument('segment')
    p.add_argument('--fraction',type=float,default=.25)
    p.add_argument('--polarity-control',help='rebuild masks with both contrast signs, matching this traffic head')
    a = p.parse_args()
    if a.polarity_control is not None and not a.polarity_control.isidentifier():
        p.error('use a local control identifier')
    if not all(k.isidentifier() for k in (a.name,a.baseline,a.segment)) or not 0<a.fraction<=.5:
        p.error('invalid experiment or replacement share')
    with lock('traffic_head.lock'):
        fit(a.name,a.baseline,a.segment,a.fraction,polarity_control=a.polarity_control)


if __name__=='__main__':
    main()
