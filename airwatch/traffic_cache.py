"""Prepare isolated secondary-aircraft outline examples from offline training clips."""
import argparse
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np

from .images import Sweep
from .masks import masks
from .recordings import MODELS
from .traffic_views import eligible
from .weather_data import MODES,ROOT,TRAIN


def recipe_hash():
    recipe = sha256(str((MODELS,cv2.__version__,np.__version__)).encode())
    for script in ('traffic_cache','traffic_views','images','masks','recordings'):
        recipe.update(Path(__file__).with_name(script+'.py').read_bytes())
    return recipe


def _sources(groups):
    groups = tuple(groups)
    if not groups or not set(groups)<=set(TRAIN) or len(set(groups))!=len(groups):
        raise ValueError('use unique training groups only')
    runs = {g+'_'+m for g in groups for m in MODES}
    recipe = recipe_hash()
    for rec,primary,candidates in eligible(groups):
        run = rec.path.parent.name
        if run not in runs or primary not in MODELS or set(candidates)!=set(MODELS)-{primary}:
            raise ValueError('unexpected training recording or actors')
        source = run+'/'+rec.path.name
        # Include the actual selection and geometry as well as the capture bytes.
        key = recipe.copy()
        key.update(str((source,primary)).encode())
        for path in (rec.path.parent/'request.json',rec.path/'trial.json',rec.path/'film.json',
                     rec.path/'timestamps.csv',rec.path/'Live.mp4'):
            with path.open('rb') as stream:
                digest = sha256()
                for block in iter(lambda:stream.read(1024*1024),b''):
                    digest.update(block)
                key.update(digest.digest())
        for name,(gt,valid) in candidates.items():
            key.update(name.encode())
            key.update(valid.tobytes())
            for field in ('state','center','size','aspect'):
                key.update(gt[field][valid].tobytes())
        dest = ROOT/'traffic'/recipe.hexdigest()/run/(rec.path.name+'.npz')
        yield rec,candidates,source,key.hexdigest(),dest


def _capture(rec,candidates):
    lens = rec.lenses[0]
    if lens.model!=1 or np.any(lens.k):
        raise ValueError('expected undistorted pinhole camera')
    sweep = Sweep()
    last = {name:-np.inf for name in candidates}
    # Decode once, retaining the same motion history for every actor.
    if not any(valid[::2].any() for _,valid in candidates.values()):
        return
    for i,frame in rec.frames(2):
        t = rec.times[i]
        if sweep.history and t<=sweep.history[-1][0]:
            continue
        planes = sweep.update(rec.crop(frame),t)
        if planes is None:
            continue
        for name,(gt,valid) in candidates.items():
            if not valid[i] or t-last[name]<.125:
                continue
            center,width = gt['center'][i],gt['size'][i,0]
            mask = masks(name,lens,gt['state'][i],center,width)
            # Same padded crop and half-pixel convention as weather_data.cache.
            s = width/64
            mat = np.array([[s,0,center[0]-95.5*s],[0,s,center[1]-55.5*s]],'f')
            raw = np.stack([cv2.warpAffine(p,mat,(192,112),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                                           borderMode=cv2.BORDER_REPLICATE) for p in planes])
            yield raw,mask,MODELS.index(name),t,i,gt['aspect'][i]
            last[name] = t


def _extract(rec,candidates):
    rows = list(_capture(rec,candidates))
    if rows:
        return {k:np.stack(col) for k,col in zip(('raw','mask','y','t','frame','aspect'),zip(*rows))}
    # Empty recordings are complete too. Resume must not decode them again.
    return dict(raw=np.empty((0,2,112,192),'u1'),mask=np.empty((0,2,56,96),'u1'),
                y=np.empty(0,int),t=np.empty(0),frame=np.empty(0,int),aspect=np.empty(0))


def _verify(data,rec,candidates,key):
    y,t,frame,aspect = (data[k] for k in ('y','t','frame','aspect'))
    raw,mask = data['raw'],data['mask']
    n = len(y)
    if (raw.shape!=(n,2,112,192) or mask.shape!=(n,2,56,96) or
            raw.dtype!=np.uint8 or mask.dtype!=np.uint8 or np.any(mask[:,0].sum((1,2))<100) or
            any(a.shape!=(n,) for a in (y,t,frame,aspect)) or
            y.dtype.kind!='i' or frame.dtype.kind!='i' or np.any((frame<0)|(frame>=len(rec.times))) or
            np.any(frame%2) or np.any(np.diff(frame)<0) or not np.isfinite(aspect).all() or
            not np.isfinite(t).all() or not np.array_equal(t,rec.times[frame])):
        raise ValueError('invalid secondary crops or timestamps')
    for label in np.unique(y):
        if not 0<=label<len(MODELS) or MODELS[label] not in candidates:
            raise ValueError('expected a secondary aircraft')
        gt,valid = candidates[MODELS[label]]
        selected = y==label
        ids = frame[selected]
        if (not valid[ids].all() or np.any(np.diff(t[selected])<.125) or
                not np.array_equal(aspect[selected],gt['aspect'][ids])):
            raise ValueError('unexpected secondary exposure')
    digest = sha256(key.encode())
    for a in (raw,mask,y,t,frame,aspect):
        digest.update(np.ascontiguousarray(a))
    return digest.hexdigest()


def _checked(groups,build=False):
    for rec,candidates,source,key,dest in _sources(groups):
        if build and not dest.exists():
            data = _extract(rec,candidates)
            signature = _verify(data,rec,candidates,key)
            dest.parent.mkdir(exist_ok=True,parents=True)
            tmp = dest.with_suffix('.pending.npz')
            np.savez(tmp,**data,source=source,key=key,signature=signature)
            tmp.replace(dest)
        else:
            with np.load(dest,allow_pickle=False) as cache:
                if cache['source'].item()!=source or cache['key'].item()!=key:
                    raise ValueError('traffic cache provenance changed: '+source)
                data = {k:cache[k] for k in ('raw','mask','y','t','frame','aspect')}
                signature = _verify(data,rec,candidates,key)
                if cache['signature'].item()!=signature:
                    raise ValueError('traffic cache contents changed: '+source)
        data['clip'] = np.full(len(data['y']),source)
        yield source,signature,data


def prepare(groups=TRAIN):
    """Resume an interrupted build, checking every completed recording."""
    cv2.setNumThreads(1)
    for source,_,data in _checked(groups,build=True):
        print(source,len(data['y']),flush=True)


def batches(groups=TRAIN):
    """Yield one nonempty weather_head.cache input per recording in capture order."""
    for _,_,data in _checked(groups):
        if len(data['y']):
            yield data


def fingerprint(groups=TRAIN):
    """Bind downstream feature caches to the ordered set of verified recordings."""
    digest = sha256()
    for _,signature,_ in _checked(groups):
        digest.update(signature.encode())
    return digest.hexdigest()


def verify_legacy_crops(expected,groups=TRAIN):
    """Recompute the original manifest fingerprint using freshly validated arrays."""
    digest = sha256()
    for source,_,data in _checked(groups):
        old = ROOT/'traffic'/(source+'.npz')
        with np.load(old,allow_pickle=False) as prior:
            if prior['source'].item()!=source:
                raise ValueError('legacy recording mismatch')
            proof = sha256(prior['key'].item().encode())
            for field in ('raw','mask','y','t','frame','aspect'):
                values = np.ascontiguousarray(data[field])
                orig = prior[field]
                if orig.dtype!=values.dtype or not np.array_equal(orig,values):
                    raise ValueError('legacy crop differs from fresh extraction')
                proof.update(values)
            if proof.hexdigest()!=prior['signature'].item():
                raise ValueError('invalid legacy signature')
            digest.update(proof.hexdigest().encode())
    if digest.hexdigest()!=expected:
        raise ValueError('legacy manifest differs from control')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--groups',choices=TRAIN,nargs='+',default=TRAIN)
    prepare(p.parse_args().groups)
