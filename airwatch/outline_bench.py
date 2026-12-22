"""Interleave batch-one outline calls on identical nonempty development descriptors."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import platform
from shutil import copyfile
from time import perf_counter_ns

import cv2
import numpy as np

FAMILIES = ('Balanced','Twin','Wide','Broad')
ENGINES = ('opencv','ort')
ARMS = [(f,b) for f in FAMILIES for b in ENGINES]
WARMUP = 24


def descriptors(groups,n):
    # The eighth view is an ideal mesh raster. Use only segmenter outputs.
    if (groups.ndim!=3 or groups.shape[1:]!=(8,1344) or groups.dtype!=np.float32
            or n<len(ARMS) or n%len(ARMS)):
        raise ValueError('invalid descriptor cache or unbalanced trial size')
    values = groups[:,:7].reshape(-1,1344)
    lengths = np.linalg.norm(values,axis=1)
    valid = lengths>0
    if (not np.isfinite(lengths).all() or not np.allclose(lengths[valid],1.,rtol=1e-5)
            or valid.sum()<n+WARMUP):
        raise ValueError('need sufficient normalized silhouettes')
    indices = np.random.default_rng(2703).choice(np.flatnonzero(valid),n+WARMUP,replace=False)
    return np.ascontiguousarray(values[indices])


def runtime(data,engine):
    if engine=='opencv':
        model = cv2.dnn.readNetFromONNX(np.frombuffer(data,dtype='u1'))
        model.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        model.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        def forward(x):
            model.setInput(x)
            return model.forward()[0]
    elif engine=='ort':
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        session = ort.InferenceSession(data,sess_options=opts,providers=['CPUExecutionProvider'])
        if session.get_providers()!=['CPUExecutionProvider']:
            raise ValueError('expected CPU execution')
        def forward(x):
            return session.run(['scores'],{'outline':x})[0][0]
    else:
        raise ValueError('unknown inference backend')
    def classify(vec):
        scores = forward((vec*10).reshape(1,1,28,48))
        q = np.exp(scores-scores.max())
        return q/q.sum()
    return classify


def compare(a,b):
    if a.ndim!=2 or a.shape!=b.shape or not len(a) or a.shape[1]!=5:
        raise ValueError('unmatched predictions')
    for x in (a,b):
        if (not np.isfinite(x).all() or np.any(x<0) or not np.allclose(x.sum(axis=1),1.,rtol=1.e-5)):
            raise ValueError('invalid probabilities')
    delta = np.max(np.abs(a.astype(float)-b),axis=1)
    return dict(max_probability_delta=float(delta.max()),over_1e_minus_5=int((delta>1.e-5).sum()),
                leader_changes=int(np.count_nonzero(a.argmax(axis=1)!=b.argmax(axis=1))))


def order(i):
    # Balance which implementation runs first, including within each back-end pair.
    shift = (i//2)%len(FAMILIES)
    families = FAMILIES[shift:]+FAMILIES[:shift]
    return [(f,b) for f in families for b in (ENGINES if i%2==0 else ENGINES[::-1])]


def trial(seed,inputs,models,reference):
    engines = {(f,b):runtime(models[f],b) for f,b in ARMS}
    samples = inputs[WARMUP:]
    values = {arm:np.empty((len(samples),5),dtype='f') for arm in ARMS}
    costs = {arm:np.empty(len(samples),dtype=float) for arm in ARMS}
    for x in inputs[:WARMUP]:
        for engine in engines.values():
            engine(x)
    for i,x in enumerate(samples):
        for arm in order(i):
            classify = engines[arm]
            t = perf_counter_ns()
            y = classify(x)
            dt = perf_counter_ns()-t
            values[arm][i] = y
            costs[arm][i] = dt/1000.
    for family in FAMILIES:
        agreement = compare(*(values[family,b] for b in ENGINES))
        row = dict(seed=seed,family=family,n=len(samples),model_bytes=len(models[family]),
                   model_sha256=sha256(models[family]).hexdigest(),**agreement)
        key = family+str(seed)
        if key not in reference:
            reference[key] = values[family,'opencv'].copy()
        for b in ENGINES:
            match = compare(reference[key],values[family,b])
            row[b+'_ref_delta'] = match['max_probability_delta']
            row[b+'_ref_changes'] = match['leader_changes']
            times = costs[family,b]
            for q in (50,95,99):
                row[f'{b}_us{q}'] = round(float(np.percentile(times,q)),3)
            row[b+'_over_1ms'] = int((times>1000).sum())
        yield row


def prepare(seeds,n):
    from .broad_audit import verify
    from .recordings import read
    from .weather_data import ROOT
    if not seeds or min(seeds)<1 or len(set(seeds))!=len(seeds):
        raise ValueError('need unique training seeds')
    for seed in sorted(set(seeds)|{811}):
        verify(seed)
    cache = ROOT/read(ROOT/'Balanced811'/'head.json')['cache']
    with np.load(cache,allow_pickle=False) as z:
        inputs = descriptors(z['x'],n)
    models = {f+str(s):(ROOT/f'{f}{s}'/'outline.onnx').read_bytes() for s in seeds for f in FAMILIES}
    return seeds,inputs,models,{}


def benchmark(seeds,inputs,models,reference):
    import onnxruntime as ort
    meta = dict(seeds=seeds,n=len(inputs)-WARMUP,warmup=WARMUP,threads=1,backend='cpu',opencv=cv2.__version__,
                onnxruntime=ort.__version__,numpy=np.__version__,python=platform.python_version(),
                machine=platform.machine(),system=platform.system(),
                input_sha256=sha256(inputs.tobytes()).hexdigest())
    previous = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        results = [row for s in seeds for row in trial(s,inputs,{f:models[f+str(s)] for f in FAMILIES},reference)]
    finally:
        cv2.setNumThreads(previous)
    return meta,results


def write_json(file,data):
    with file.open('x',encoding='utf8') as stream:
        json.dump(data,stream,indent=2,sort_keys=True,allow_nan=False)


def export(dest,seeds,inputs,models,reference):
    dest.mkdir()
    copyfile(__file__,dest/'outline_bench.py')
    np.savez(dest/'samples.npz',inputs=inputs,**reference)
    for name,data in models.items():
        (dest/(name+'.onnx')).write_bytes(data)
    files = {p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(dest.iterdir())}
    write_json(dest/'manifest.json',dict(seeds=seeds,warmup=WARMUP,files=files))


def restore(folder):
    manifest = json.loads((folder/'manifest.json').read_text(encoding='utf8'))
    seeds = manifest['seeds']
    if (not seeds or any(type(s)!=int or s<1 for s in seeds) or len(seeds)!=len(set(seeds))
            or manifest['warmup']!=WARMUP):
        raise ValueError('unexpected seed list or warmup')
    names = {f+str(s) for s in seeds for f in FAMILIES}
    files = {'samples.npz','outline_bench.py'}|{k+'.onnx' for k in names}
    if (set(manifest['files'])!=files or sha256(Path(__file__).read_bytes()).hexdigest()!=manifest['files']['outline_bench.py']
            or any(sha256((folder/k).read_bytes()).hexdigest()!=manifest['files'][k] for k in files)):
        raise ValueError('changed portable benchmark')
    with np.load(folder/'samples.npz',allow_pickle=False) as z:
        x = z['inputs']
        ref = {k:z[k] for k in names}
    n = len(x)-WARMUP
    if (n<1 or n%len(ARMS) or x.shape!=(len(x),1344) or x.dtype!=np.float32
            or not np.allclose(np.linalg.norm(x,axis=1),1.,rtol=1.e-5)
            or any(v.shape!=(n,5) for v in ref.values())):
        raise ValueError('invalid reference data')
    return seeds,x,{k:(folder/(k+'.onnx')).read_bytes() for k in names},ref


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('seeds',type=int,nargs='*')
    p.add_argument('--n',type=int)
    p.add_argument('--export',action='store_true')
    p.add_argument('--replay',type=Path,help='portable benchmark folder, output in current directory')
    a = p.parse_args()
    if a.replay is not None:
        if a.seeds or a.n is not None or a.export:
            p.error('use the exported settings unchanged')
        dest = Path.cwd()/a.name
    else:
        from .weather_data import ROOT
        dest = ROOT/a.name
    if not a.name.isidentifier() or dest.exists():
        p.error('provide a fresh local name')
    batch = restore(a.replay) if a.replay is not None else prepare(a.seeds,256 if a.n is None else a.n)
    info,results = benchmark(*batch)
    dest.mkdir()
    write_json(dest/'run.json',info)
    with (dest/'scores.csv').open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    if a.export:
        export(dest/'portable',*batch)
    for r in results:
        print(*(r[k] for k in ('seed','family','opencv_us95','ort_us95','max_probability_delta','leader_changes')))
