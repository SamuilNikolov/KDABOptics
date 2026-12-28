"""Run two recognition profiles in alternating order on the same recorded image pairs."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import platform
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import scipy

from .infer import DEFAULT,WORK,Network
from .moving_replay import simulate
from .reserve_protocol import ROOT,NETWORKS,digest,identifier,write_once

PROFILES=('bundled','guarded')


def fingerprint():
    """Record the current models and implementation before any paired inference."""
    paths=[DEFAULT if DEFAULT.is_file() else WORK/'detail.onnx',*[ROOT/x for x in NETWORKS]]
    hashes=[digest(path) for path in paths]
    model=Network(paths[0])
    backend=model.backend
    runtime=cv2.__version__
    if backend!='opencv':
        import onnxruntime
        runtime=onnxruntime.__version__
    names=('paired_models','moving_replay','stabilized_eye','pixel_tracks','tower',
           'infer','run','images','live_group','reserve_protocol')
    return dict(protocol='paired_models_v1',mode='registered',python=platform.python_version(),
                numpy=np.__version__,scipy=scipy.__version__,opencv=cv2.__version__,
                backend=backend,runtime=runtime,providers=model.providers,
                model_sha256=dict(bundled=hashes[:1],guarded=hashes[1:]),
                implementation_sha256={k:digest(Path(__file__).with_name(k+'.py')) for k in names})


def image_signature(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete source')
    return identifier([[digest(base/i/k) for k in ('capture.json','frames.mjpg')] for i in ('0','1')])


def verify(left,right):
    if left['cameras']!=right['cameras']:
        raise ValueError('different camera inputs')
    for k in ('shot','sky','mode','edge'):
        if left['summary'][k]!=right['summary'][k]:
            raise ValueError('different source condition')
    if (left['summary']['profile'],right['summary']['profile'])!=('Silhouette','Guarded 811'):
        raise ValueError('wrong model profiles')
    def schedule(item):
        return [(r['slot'],r['available']) for r in item['samples']]
    a=schedule(left)
    if not a or a!=schedule(right) or any(x[0]>=y[0] for x,y in zip(a,a[1:])):
        raise ValueError('unpaired input slots or registered crop availability')


def process(base,out,first,config,stopped):
    if first not in PROFILES:
        raise ValueError('unknown profile')
    order=[first,PROFILES[1-PROFILES.index(first)]]
    key=image_signature(base)
    identity=dict(input_sha256=key,config_sha256=identifier(config),order=order)
    destination=out/base.name
    if destination.exists():
        record=json.loads((destination/'pair.json').read_text())
        if any(record[k]!=v for k,v in identity.items()):
            raise ValueError('existing run has different input, model or order')
        for profile in order:
            if digest(destination/profile/'motion.json')!=record['outputs'][profile]:
                raise ValueError('existing model output changed')
        return 'verified'
    with TemporaryDirectory(dir=out) as temporary:
        stage=Path(temporary)/'new'
        data={}
        hashes={}
        for profile in order:
            if stopped():
                raise InterruptedError('stopped')
            run=simulate(base,'registered',profile,stopped)
            data[profile]=run
            target=stage/profile
            target.mkdir(parents=True)
            with (target/'motion.json').open('x') as file:
                json.dump(run,file,allow_nan=False,separators=(',',':'))
            hashes[profile]=digest(target/'motion.json')
            (target/'complete').write_text('registered/'+profile)
        verify(data['bundled'],data['guarded'])
        if identity['input_sha256']!=image_signature(base):
            raise ValueError('source images changed during processing')
        write_once(stage/'pair.json',dict(identity,outputs=hashes))
        if stopped():
            raise InterruptedError('stopped')
        stage.rename(destination)
    return 'processed'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',nargs='+',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if (len({x.name for x in a.pairs})!=len(a.pairs)
            or (a.until is not None and a.until.tzinfo is None)):
        p.error('distinct pair names and a UTC offset required')
    def stop():
        return (any((d/'STOP').exists() for d in [a.out,*a.stop_dir])
                or (a.until is not None and datetime.now(timezone.utc)>=a.until))
    if stop():
        raise SystemExit('stopped')
    cv2.setNumThreads(1)
    a.out.mkdir(parents=True,exist_ok=True)
    config=fingerprint()
    pairs=sorted(a.pairs,key=lambda x:identifier(x.name))
    config['order_sha256']=identifier([x.name for x in pairs])
    manifest=a.out/'manifest.json'
    if not manifest.exists():
        write_once(manifest,config)
    elif json.loads(manifest.read_text())!=config:
        raise ValueError('use a fresh output for changed source lists or configurations')
    for i,base in enumerate(pairs):
        if stop():
            raise SystemExit('stopped')
        status=process(base,a.out,PROFILES[i%2],config,stop)
        print(i+1,'/',len(pairs),status,flush=True)


if __name__=='__main__':
    main()
