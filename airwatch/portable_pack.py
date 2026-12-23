"""Build an offline development replay for local Windows and Apple Silicon comparisons."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

import cv2
import numpy as np

from .portable_replay import CLIPS,N,snapshot
from .recordings import Recording,STORE,read
from .reserve_protocol import NETWORKS,PROJECT,ROOT,digest,identifier
from .reserve_run import verified

MODULES = ('__init__','compare','geometry','images','infer','recordings','refine','shape',
           'wide','release','recheck','run','portable_replay')
CASES = ('DA42_departure_blue_1280','DA42_departure_blue_1920',
         'DA62_landing_stock_1920','DA62_landing_stock_1280')
CAMERA = ('enu','forward','right','up','projection','fit','fov','height','cx','cy','f_px','k')
GUIDE = """# KDAB guarded development replay

Local research use. See SOURCES.md in this kit for attribution and sharing limits.
Keep credits on these original simulated videos. No training labels or ADS-B feed.

From this extracted directory use Python 3.11+ in a fresh environment with NumPy,
SciPy, Pillow, pyproj, opencv-python (FFmpeg enabled, 4.9+) and onnxruntime.
Run these from the directory containing this file.

    python -m airwatch.portable_replay cpu.json
    python -m airwatch.portable_replay opencv.json --backend opencv

On an Apple Silicon install with Core ML available, also try

    python -m airwatch.portable_replay coreml.json --backend coreml

Only the patch detector changes backend. The two mask and outline pairs use OpenCV CPU.
Provider registration cannot establish what fraction of the graph ran on the accelerator.
Compare identical manifest fingerprints. Check same_decoded_pixels first, then track ID
and label changes, abstentions and maximum angular drift against the Windows CPU output.
These compare replay reproducibility, not truth. ID switches can inflate drift.
A is the blue DA42 departure and B is the stock DA62 landing. Both include other traffic.
Each has 540 native heavy-rain frames at 30 Hz. Inference includes cropping, tracking,
geometry and publication. The combined timing adds serial decoding including first open.
Hashing, result serialization, model loading, live capture, rendering and display are excluded.
No warmup frames discarded. Do not treat the offline budget count as live throughput.
"""


def encode(value):
    return (json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()


def clip(plan,token,records,study,case):
    source = plan['sources'][case]
    path = STORE/source['path']
    if any(digest(path/k)!=source['hashes'][k] for k in ('trial.json','film.json','Live.mp4','timestamps.csv')):
        raise ValueError('changed development source')
    rec = Recording(path)
    file = case+'_guarded.json'
    rows,checksum = verified(study/file,dict(plan=token,clip=case,method='guarded'))
    if (checksum!=records[file] or len(rows)!=N or len(rec.scene)!=N or rec.fps!=30
            or any(f['frame']!=i or f['t']!=rec.scene[i] for i,f in enumerate(rows))):
        raise ValueError('reference clock or fingerprint mismatch')
    meta = read(path/'trial.json')
    camera = {k:meta['lenses']['cam0'][k] for k in CAMERA}
    pixels = sha256()
    for _,image in rec.frames(decoder_threads=1):
        pixels.update(np.ascontiguousarray(rec.crop(image)))
    return {'Live.mp4':(path/'Live.mp4').read_bytes(),
            'trial.json':encode(dict(edge=meta['edge'],lenses=dict(cam0=camera))),
            'film.json':encode(dict(camera_indices=[0],serials=list(range(N)),output_fps=30)),
            'timestamps.csv':('serial,capture,scene_s\n'+''.join(
                f'{i},{float(t)},{float(t)}\n' for i,t in enumerate(rec.scene))).encode(),
            'reference.json':encode(dict(pixels=pixels.hexdigest(),
                                          frames=[snapshot(f['observations']) for f in rows]))}


def build(study,out):
    if out.exists():
        raise FileExistsError(out)
    plan = read(study/'plan.json')
    token = identifier(plan)
    receipt = read(study/'complete.json')
    data = receipt['data']
    if (not plan['development_only'] or token!=data['plan'] or receipt['sha256']!=identifier(data)
            or plan['runtime']['backend']!='cpu'):
        raise ValueError('expected completed CPU development study')
    files = {'README.md':GUIDE.encode(),'SOURCES.md':(PROJECT/'docs/SOURCES.md').read_bytes()}
    for name in ['sitegeo.py','optics.py']+[f'airwatch/{m}.py' for m in MODULES]:
        body = (PROJECT/name).read_bytes()
        if name in plan['dependencies'] and sha256(body).hexdigest()!=plan['dependencies'][name]:
            raise ValueError('changed pipeline source '+name)
        files[name] = body
    for i,name in enumerate(NETWORKS):
        body = (ROOT/name).read_bytes()
        if sha256(body).hexdigest()!=plan['models'][name]:
            raise ValueError('changed model '+name)
        files[f'net{i}.onnx'] = body
    for key,case in zip(CLIPS,CASES,strict=True):
        print(key,case,flush=True)
        for name,body in clip(plan,token,data['records'],study,case).items():
            files[key+'/'+name] = body
    files['manifest.json'] = encode(dict(source_plan=token,options=plan['analyzer'],
                                       files={k:sha256(v).hexdigest() for k,v in files.items()}))
    with ZipFile(out,'x') as archive:
        for k,v in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info,v,compress_type=ZIP_DEFLATED)
    print(digest(out),out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    build(args.study,args.out)
