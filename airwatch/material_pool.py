"""Causally pool two silhouette models. Replay cached crops, verify both unpooled endpoints."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import cv2
import numpy as np

from .geometry import accept_outline
from .material_cadence import prepare
from .material_matrix import cached,configs,digest,grade,summarize
from .material_report import collect,combine,FLIGHTS
from .material_trials import COATS
from .recordings import MODELS,evaluation_labels
from .score import table
from .shape import OutlineHistory,blend
from .weather_data import ROOT

WEIGHTS = (0.,.25,.5,.75,1.)
WINDOWS = (.6,1.2,2.4)


def replay(rows,images,grid,models):
    # Endpoints use just one of the two models. Intermediate weights fall
    # back to a single valid mask. Count at most one vote per track per tick.
    keys = [(w,t,'pool') for w in WEIGHTS for t in WINDOWS]
    state = {}
    out = {}
    for key in keys:
        state[key] = OutlineHistory(key[1])
        out[key] = np.full(len(rows),'',dtype='U12')
    for i,((k,ident,n,width,x,y,valid),(gray,motion)) in enumerate(zip(rows,images)):
        a,b = [m.predict(gray,motion)[1] for m in models]
        votes = {w:blend(a,b,w) for w in WEIGHTS}
        for key,obj in state.items():
            p = votes[key[0]]
            r = obj.accumulate(int(ident),grid[int(k)],[] if p is None else [p])
            if valid and accept_outline(r,n,width):
                out[key][i] = MODELS[int(np.argmax(r[0]))]
    return out


def source_info(paths):
    _,manifest = collect(paths)
    sessions = list(manifest.values())
    ref = sessions[0]
    if any(x['version']!=ref['version'] or x['models']!=ref['models'] for x in sessions):
        raise ValueError('expected one detector and identical heads across all passes')
    version = ref['version']
    if (any(digest(Path(__file__).with_name(name+'.py'))!=h for name,h in version['source'].items())
            or cv2.__version__!=version['opencv'] or np.__version__!=version['numpy']):
        raise ValueError('capture cache environment changed')
    clips = {k:v for s in sessions for k,v in s['recordings'].items()}
    if len(clips)!=len(COATS)*len(FLIGHTS):
        raise ValueError('expected four complete matched sets')
    return ref,clips


def references(paths,choices):
    expected = {}
    for path in paths:
        with (path/'ticks.csv').open(encoding='utf8') as f:
            for r in csv.DictReader(f):
                for i,c in enumerate(choices):
                    if (r['head'],r['mode'])==c:
                        key = r['actor'],r['phase'],float(r['tick']),float(i)
                        if key in expected:
                            raise ValueError('duplicate reference tick')
                        expected[key] = tuple(r[k] for k in COATS)
    if not expected:
        raise ValueError('no reference labels')
    return expected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    p.add_argument('--first',nargs=2,required=True,metavar=('HEAD','MODE'))
    p.add_argument('--second',nargs=2,required=True,metavar=('HEAD','MODE'))
    a = p.parse_args()
    if not all(x.isidentifier() for x in [a.name,*a.runs]):
        p.error('use local experiment identifiers')
    paths = [ROOT/x for x in a.runs]
    base,clips = source_info(paths)
    cv2.setNumThreads(1)
    choices = [tuple(a.first),tuple(a.second)]
    expected = references(paths,choices)
    models = []
    for head,mode in choices:
        saved = base['models'][head]
        ((segment,_,_),model), = configs([head],[mode]).items()
        if digest(ROOT/segment/'mask.onnx')!=saved['mask'] or digest(ROOT/head/'outline.onnx')!=saved['head']:
            raise ValueError('model weights changed')
        models.append(model)
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    fp = json.dumps(base['version'],sort_keys=True)
    flights = defaultdict(dict)
    by_coat = []
    decisions = []
    for actor,phase in sorted(FLIGHTS):
        recs,grid,indices,_,_ = prepare(actor,phase,base['take'],30,.002,True)
        results = {}
        for coat,rec,idx in zip(COATS,recs,indices):
            # A cache miss must not generate a new detector trial.
            ref = clips[rec.path.parent.name]['key']
            if not (ROOT/'material_cache'/(ref+'.npz')).is_file():
                raise ValueError('missing material cache, rerun the source screen')
            rows,imgs,key = cached(rec,idx,grid,None,base['sweep'],fp,ROOT/'material_cache')
            if key!=ref:
                raise ValueError('source mismatch')
            labels = replay(rows,imgs,grid,models)
            results[coat] = grade(rows,labels,evaluation_labels(rec),idx)
        totals,coats,ticks = summarize(actor,phase,grid,results,labels,base['sweep'])
        for r in ticks:
            if r['segment']==.5:
                decisions.append(dict(actor=actor,phase=phase,tick=r['tick'],window_s=r['head'],
                                      **{k:r[k] for k in COATS}))
            if r['segment'] in (0.,1.) and r['head']==1.2:
                if expected.pop((actor,phase,r['tick'],r['segment']))!=tuple(r[k] for k in COATS):
                    raise ValueError('single-model result changed')
        for r in totals:
            key = r['segment'],r['head']
            flights[key][actor,phase] = r,{c['coat']:c for c in coats if (c['segment'],c['head'])==key}
        for r in coats:
            r['second_weight'],r['window_s'] = r.pop('segment'),r.pop('head')
        by_coat.extend(coats)
        print(actor,phase,'verified',len(grid),flush=True)
    if expected:
        raise ValueError('unmatched endpoint decisions')
    rows = [dict(first='/'.join(a.first),second='/'.join(a.second),second_weight=w,window_s=t,
                 detector=base['detector'],sweep=base['sweep'],**combine(f)) for (w,t),f in flights.items()]
    table(folder/'comparison.csv',rows)
    table(folder/'conditions.csv',by_coat)
    table(folder/'equal_ticks.csv',decisions)
    (folder/'inputs.json').write_text(json.dumps(dict(options=vars(a),clips=clips,base=base),indent=2),
                                       encoding='utf8')


if __name__=='__main__':
    main()
