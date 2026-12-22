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
from .recordings import WORK
from .score import table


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
    args = parser.parse_args()
    if args.iterations<1:
        parser.error('iterations must be positive')
    enabled = ['opencv']
    if importlib.util.find_spec('onnxruntime'):
        import onnxruntime as ort
        enabled.append('cpu')
        if 'CoreMLExecutionProvider' in ort.get_available_providers():
            enabled.append('coreml')
    benchmark(args.providers or enabled,args.iterations)
