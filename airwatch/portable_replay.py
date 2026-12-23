"""Compare a full offline guarded pipeline against the Windows development replay."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
from time import perf_counter

import cv2
import numpy as np

from .infer import Network
from .recordings import Recording,read
from .run import Analyzer

CLIPS = ('A720','A1080','B1080','B720')
N = 540


def snapshot(obs):
    rows = {}
    for o in obs:
        key = str(o['track'])
        ray = np.asarray(o['ray_enu'],float)
        if key in rows or ray.shape!=(3,) or not np.isclose(np.linalg.norm(ray),1):
            raise ValueError('duplicate track or invalid direction')
        rows[key] = [o['model'],ray.tolist()]
    return rows


def differences(control,trial):
    if not control or len(control)!=len(trial):
        raise ValueError('unpaired replay')
    changed = missing = extra = common = labels = lost = gained = 0
    errors = []
    for a,b in zip(control,trial,strict=True):
        missing += len(a.keys()-b.keys())
        extra += len(b.keys()-a.keys())
        different = a.keys()!=b.keys()
        for track in a.keys() & b.keys():
            common += 1
            (m,x),(n,y) = a[track],b[track]
            different |= m!=n
            labels += m!=n and None not in (m,n)
            lost += m is not None and n is None
            gained += m is None and n is not None
            # Unit-vector chord stays well-conditioned at very small angles.
            errors.append(np.degrees(2*np.arcsin(min(1,np.linalg.norm(np.subtract(x,y))/2))))
        changed += different
    return dict(changed_frames=changed,missing_ids=missing,extra_ids=extra,shared_ids=common,
                label_swaps=labels,new_abstentions=lost,new_labels=gained,
                max_ray_delta_deg=float(max(errors)) if common else None)


def timings(costs):
    a = np.asarray(costs,float)
    if a.shape!=(N,2) or not np.isfinite(a).all() or np.min(a)<0:
        raise ValueError('invalid timings')
    def summary(ms):
        return dict(p50_ms=round(float(np.median(ms)),4),p95_ms=round(float(np.percentile(ms,95)),4),
                    over_30hz=int((ms>1000/30).sum()))
    return dict(inference=summary(a[:,1]),decode_and_infer=summary(a.sum(axis=1)))


def replay(folder,net,weights,options):
    rec = Recording(folder)
    if (len(rec.scene)!=N or rec.fps!=30 or not np.isfinite(rec.scene).all()
            or not np.all(np.diff(rec.scene)>0) or set(rec.lenses)!={0}):
        raise ValueError('expected a complete single-camera sequence')
    segment,outline,mask,head = weights
    engine = Analyzer(rec.lenses,net,segment=segment,outline=outline,pair=(mask,head),**options)
    decoded = sha256()
    frames,costs = [],[]
    stream = rec.frames(decoder_threads=1)
    try:
        for i,t in enumerate(rec.scene):
            a = perf_counter()
            j,image = next(stream)
            b = perf_counter()
            obs = engine.step({0:rec.crop(image)},float(t))
            c = perf_counter()
            if j!=i:
                raise ValueError('frame sequence mismatch')
            costs.append([1000*(b-a),1000*(c-b)])
            decoded.update(np.ascontiguousarray(rec.crop(image)))
            frames.append(snapshot(obs))
    finally:
        stream.close()
    return frames,decoded.hexdigest(),timings(costs)


def verify(root):
    path = root/'manifest.json'
    manifest = read(path)
    for name,digest in manifest['files'].items():
        file = root/name
        if not file.resolve().is_relative_to(root.resolve()) or sha256(file.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'file mismatch {name}')
    return manifest,sha256(path.read_bytes()).hexdigest()


def run(root,backend):
    import onnxruntime as ort
    import scipy
    import pyproj
    settings,fingerprint = verify(root)
    cv2.setNumThreads(2)
    cv2.ocl.setUseOpenCL(False)
    weights = [root/f'net{i}.onnx' for i in range(5)]
    net = Network(weights[0],backend=backend)
    results = {}
    for key in CLIPS:
        folder = root/key
        frames,pixels,stats = replay(folder,net,weights[1:],settings['options'])
        reference = read(folder/'reference.json')
        results[key] = dict(**stats,**differences(reference['frames'],frames),
                            same_decoded_pixels=pixels==reference['pixels'],pixels_sha256=pixels)
        print(key,results[key],flush=True)
    return dict(manifest_sha256=fingerprint,source_plan=settings['source_plan'],backend=backend,
                providers=net.providers,system=platform.system(),machine=platform.machine(),
                python=platform.python_version(),numpy=np.__version__,scipy=scipy.__version__,
                opencv=cv2.__version__,pyproj=pyproj.__version__,onnxruntime=ort.__version__,
                frames_per_clip=N,results=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--backend',choices=('cpu','opencv','coreml'),default='cpu')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('choose a new output')
    result = run(Path(__file__).resolve().parents[1],args.backend)
    with args.output.open('x',encoding='utf8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write('\n')
