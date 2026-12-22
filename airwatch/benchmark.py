"""Single-batch latency and numerical agreement for this machine. No downloads."""
import argparse
import hashlib
import importlib.util
import platform
import sys
from time import perf_counter

import cv2
import numpy as np

from .infer import DEFAULT, Network
from .images import extract,fill_batch
from .recordings import WORK
from .score import table


def benchmark_patches(iterations):
    """Measure input preparation only. Alternate execution order within each pair."""
    cv2.setNumThreads(1)
    rng = np.random.default_rng(771)
    planes = rng.integers(0,256,(2,720,1280),dtype='u1')
    buf = np.zeros((8,2,56,96),'f')
    rows = []
    for count in (4,8,30):
        windows = [(rng.uniform(0,1280),rng.uniform(0,720),rng.uniform(45,324)) for _ in range(count)]
        reference = np.asarray([extract(planes,*w) for w in windows],dtype='f')
        for start in range(0,count,len(buf)):
            batch = windows[start:start+len(buf)]
            fill_batch(buf,planes,batch)
            np.testing.assert_array_equal(buf[:len(batch)],reference[start:start+len(batch)])
        times = {'list':[],'buffer':[]}
        for i in range(iterations+4):
            for mode in (('buffer','list') if i%2 else ('list','buffer')):
                begin = perf_counter()
                if mode=='list':
                    inputs = [extract(planes,*w) for w in windows]
                    for start in range(0,count,len(buf)):
                        xs = inputs[start:start+len(buf)]
                        buf[:len(xs)] = xs
                    del xs,inputs
                else:
                    for start in range(0,count,len(buf)):
                        fill_batch(buf,planes,windows[start:start+len(buf)])
                elapsed = (perf_counter()-begin)*1e3
                if i>=4:
                    times[mode].append(elapsed)
        for mode,elapsed in times.items():
            a,b = np.percentile(elapsed,[50,95])
            print(count,mode,round(float(a),3),round(float(b),3))
            rows.append(dict(platform=platform.system(),arch=platform.machine(),opencv=cv2.__version__,
                             numpy=np.__version__,windows=count,mode=mode,iterations=len(elapsed),
                             ms50=round(float(a),4),ms95=round(float(b),4)))
    WORK.mkdir(parents=True,exist_ok=True)
    table(WORK/'patches.csv',rows)


def benchmark(providers,iterations=300):
    cv2.setNumThreads(2)
    rng = np.random.default_rng(701)
    xs = rng.standard_normal((10,8,2,56,96),dtype='f')
    reference = Network(backend='opencv')
    expected = np.stack([reference(x) for x in xs])
    rows = []
    for provider in providers:
        start = perf_counter()
        net = Network(backend=provider)
        elapsed = (perf_counter()-start)*1000
        out = np.stack([net(x) for x in xs])
        diff = np.max(abs(out-expected))
        agree = np.mean(out[:,:,:6].argmax(-1)==expected[:,:,:6].argmax(-1))
        times = []
        for i in range(iterations+30):
            x = xs[i%len(xs)]
            t = perf_counter()
            net(x)
            if i>=30:
                times.append((perf_counter()-t)*1e3)
        row = dict(platform=platform.system(),arch=platform.machine(),python=sys.version.split()[0],
                   opencv=cv2.__version__,backend=provider,providers=' '.join(net.providers),
                   load_ms=elapsed,ms50=np.median(times),ms95=np.percentile(times,95),
                   iterations=len(times),max_abs=diff,top1_agreement=agree,
                   sha256=hashlib.sha256(DEFAULT.read_bytes()).hexdigest())
        print(provider,'ms',round(row['ms50'],3),round(row['ms95'],3),'max delta',diff,'agreement',agree)
        rows.append(row)
    WORK.mkdir(parents=True,exist_ok=True)
    table(WORK/'backends.csv',rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--providers',nargs='+',choices=('opencv','cpu','coreml','cuda'))
    parser.add_argument('--iterations',type=int,default=300)
    parser.add_argument('--patches',action='store_true',help='compare input preparation without neural inference')
    args = parser.parse_args()
    if args.iterations<1:
        parser.error('iterations must be positive')
    if args.patches:
        if args.providers:
            parser.error('patch preparation does not use inference providers')
        benchmark_patches(args.iterations)
        raise SystemExit(0)
    enabled = ['opencv']
    if importlib.util.find_spec('onnxruntime'):
        import onnxruntime as ort
        enabled.append('cpu')
        if 'CoreMLExecutionProvider' in ort.get_available_providers():
            enabled.append('coreml')
    benchmark(args.providers or enabled,args.iterations)
