"""Compare outline heads on identical detector outputs from local stepped paint controls.

This is a screening experiment. Time the selected configuration in the normal,
uncached end-to-end pipeline. Aircraft state is read only by the scoring pass.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np

from .geometry import accept_outline,describe
from .infer import DetailDetector,Network,Tracker
from .material_cadence import prepare,quality,stability
from .material_eval import compare
from .material_trials import COATS,AIRFRAMES,PASSES
from .recordings import MODELS,evaluation_labels
from .refine import patch
from .score import table
from .shape import Shape,descriptor
from .weather_data import ROOT


def digest(path):
    with path.open('rb') as source:
        value = sha256()
        for block in iter(lambda:source.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def proposals(rec,indices,grid,net,sweep):
    """Collect every visible or offscreen track, including non-target clutter."""
    search = DetailDetector(net,1.,sweep)
    tracker = Tracker()
    chosen = dict(zip(indices.tolist(),range(len(grid))))
    rows = []
    images = []
    for i,frame in rec.frames():
        if i not in chosen:
            continue
        k = chosen[i]
        t = grid[k]
        boxes = search.detect(rec.crop(frame),t)
        for track in tracker.step(t,boxes):
            box = track.history[-1][1]
            visible = describe(track,rec.lenses[0],shape_only=True) is not None
            rows.append((k,track.ident,len(track.history),box.width,*box.center,visible))
            center = (box.center+.5)-.5
            images.append(np.stack([patch(p,*center,box.width) for p in search.planes]))
    return (np.asarray(rows,float).reshape(-1,7),
            np.asarray(images,dtype='u1').reshape(-1,2,56,96))


def cached(rec,indices,grid,net,sweep,fingerprint,folder):
    s = sha256(fingerprint.encode())
    for name in ('Live.mp4','film.json','trial.json','timestamps.csv'):
        s.update(digest(rec.path/name).encode())
    s.update(indices.tobytes())
    s.update(grid.tobytes())
    key = s.hexdigest()
    path = folder/(key+'.npz')
    if not path.exists():
        rows,images = proposals(rec,indices,grid,net,sweep)
        scratch = path.with_suffix('.tmp.npz')
        np.savez(scratch,rows=rows,images=images,key=key)
        scratch.replace(path)
    with np.load(path,allow_pickle=False) as bundle:
        rows,images = bundle['rows'],bundle['images']
        if bundle['key'].item()!=key or len(rows)!=len(images):
            raise ValueError('inconsistent track cache')
    return rows,images,key


def predict(rows,images,grid,models):
    """Only timestamps, estimated tracks, image patches and weights enter here."""
    for model in models.values():
        model.tracks.clear()
    out = {key:np.full(len(rows),'',dtype='U12') for key in models}
    for i,((k,ident,n,width,x,y,valid),(gray,motion)) in enumerate(zip(rows,images)):
        vectors = {}
        for config,model in models.items():
            segment,head,mode = config
            key = segment,mode
            if key not in vectors:
                vectors[key] = descriptor(model.segment(gray,motion))
            prob = model.classify(vectors[key])
            r = model.accumulate(int(ident),grid[int(k)],[] if prob is None else [prob])
            if valid and accept_outline(r,n,width):
                out[config][i] = MODELS[int(np.argmax(r[0]))]
    return out


def grade(rows,predictions,truth,indices):
    best = np.full(len(indices),.25)
    selected = np.full(len(indices),-1,int)
    for j,(k,ident,n,width,x,y,valid) in enumerate(rows):
        if not valid:
            continue
        k = int(k)
        i = indices[k]
        error = np.linalg.norm(truth['center'][i]-[x,y])/truth['size'][i,0]
        if error<best[k]:
            best[k],selected[k] = error,j
    found = selected>=0
    labels = {}
    for key,pred in predictions.items():
        values = np.full(len(indices),'',dtype='U12')
        values[found] = pred[selected[found]]
        labels[key] = values
    return truth['visible'][indices],found,labels


def configs(heads,modes):
    result = {}
    for name in heads:
        if not name.isidentifier() or not name.endswith(tuple('0123456789')):
            raise ValueError('provide trained model identifiers')
        seed = name[len(name.rstrip('0123456789')):]
        segment = name if name.startswith('Standard') else 'Edge'+seed
        for mode in modes:
            result[segment,name,mode] = Shape(ROOT/segment/'mask.onnx',ROOT/name/'outline.onnx',mode)
    return result


def summarize(actor,phase,grid,runs,models,sweep):
    use = np.logical_and.reduce([v[0] for v in runs.values()])
    if not use.any():
        raise ValueError('no visible frames in common')
    summaries,coats,decisions = [],[],[]
    for key in models:
        config = dict(segment=key[0],head=key[1],mode=key[2],sweep=sweep)
        y = {c:runs[c][2][key][use] for c in COATS}
        data = {c:(grid[use],y[c],runs[c][1][use]) for c in COATS}
        values = [compare(data['stock'],data[c],actor) for c in COATS]
        for c,v in zip(COATS,values):
            # Ticks are common by construction. This is not the physical clock error.
            v.pop('max_offset_ms')
            coats.append(dict(**config,actor=actor,phase=phase,coat=c,**v))
        for i,t in enumerate(grid[use]):
            decisions.append(dict(**config,actor=actor,phase=phase,tick=t,**{c:y[c][i] for c in COATS}))
        answered = sum(v['answered'] for v in values)
        correct = sum(v['correct'] for v in values)
        summaries.append(dict(**config,**stability(actor,phase,y),
                              total=use.sum()*len(COATS),answered=answered,correct=correct,
                              wrong=answered-correct,worst_correct=min(v['correct'] for v in values)))
    return summaries,coats,decisions


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--heads',nargs='+',required=True)
    p.add_argument('--detector',required=True)
    p.add_argument('--modes',choices=('native','polarity'),nargs='+',default=['native','polarity'])
    p.add_argument('--sweep',choices=('timed','split','rank'),default='timed')
    p.add_argument('--actors',nargs='+',choices=AIRFRAMES,default=AIRFRAMES)
    p.add_argument('--phases',nargs='+',choices=PASSES,default=PASSES)
    p.add_argument('--take',type=int,default=1)
    opts = p.parse_args()
    if not all(x.isidentifier() for x in (opts.name,opts.detector)):
        p.error('expected experiment names')
    cv2.setNumThreads(1)
    models = configs(opts.heads,opts.modes)
    weights = ROOT/opts.detector/'detail.onnx'
    net = Network(weights,backend='cpu')
    options = vars(opts).copy()
    version = dict(detector=digest(weights),sweep=opts.sweep,opencv=cv2.__version__,numpy=np.__version__,
                   source={k:digest(Path(__file__).with_name(k+'.py')) for k in
                           ('images','infer','geometry','recordings','refine','material_matrix')})
    fingerprint = json.dumps(version,sort_keys=True)
    options.update(version=version,recordings={},models={})
    for m,h,mode in models:
        options['models'][h] = dict(head=digest(ROOT/h/'outline.onnx'),mask=digest(ROOT/m/'mask.onnx'))
    folder = ROOT/opts.name
    cache = ROOT/'material_cache'
    folder.mkdir(exist_ok=False,parents=True)
    cache.mkdir(exist_ok=True)
    totals,finishes,ticks = [],[],[]
    for actor in dict.fromkeys(opts.actors):
        for phase in dict.fromkeys(opts.phases):
            recs,grid,indices,observed,n = prepare(actor,phase,opts.take,30,.002,True)
            if not quality(grid,n,30):
                raise ValueError('insufficient common exposures')
            runs = {}
            for coat,rec,idx,stamps in zip(COATS,recs,indices,observed):
                rows,images,key = cached(rec,idx,grid,net,opts.sweep,fingerprint,cache)
                options['recordings'][rec.path.parent.name] = dict(
                    key=key,n=len(grid),offset_ms=float(abs(grid-stamps).max()*1000))
                results = predict(rows,images,grid,models)
                runs[coat] = grade(rows,results,evaluation_labels(rec),idx)
                print(actor,phase,coat,len(grid),len(rows),flush=True)
            a,b,c = summarize(actor,phase,grid,runs,models,opts.sweep)
            totals.extend(a)
            finishes.extend(b)
            ticks.extend(c)
            table(folder/'conditions.csv',finishes)
            table(folder/'ticks.csv',ticks)
            table(folder/'stability.csv',totals)
            (folder/'inputs.json').write_text(json.dumps(options,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
