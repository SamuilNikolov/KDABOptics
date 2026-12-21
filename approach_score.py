"""Repeat the same causal analysis on the captured, lossless monochrome frames."""
from sitegeo import ROOT,read_json,save_json,np
from proposals import Classifier,ImageTracker,weights
from gray_sequence import read
from study_images import image
from pathlib import Path
import cv2,zlib,hashlib,time,argparse
import range_score

base=ROOT/'Results/Approach'
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def frames(folder,index,window):
    rows=window['history']+window['rows']
    assert len(rows)==42 and len(window['rows'])==30
    for a,b in zip(rows,rows[1:]):
        assert a['frame']<b['frame'] and b['serial']==a['serial']+1 and b['skip']==0 and 0<b['t']-a['t']<.35
    raw,_=image(folder/f'{index:02d}.png')
    for n,(frame,q) in enumerate(zip(read(folder/f'{index:02d}.gray'),rows,strict=True)):
        assert zlib.crc32(frame)==q['crc_y'] and frame.shape==(2048,3072)
        if n==31:
            assert zlib.crc32(raw)==q['crc'] and np.array_equal(frame,cv2.cvtColor(raw,cv2.COLOR_BGR2GRAY))
        yield n,frame

def evaluate(source,variant):
    folder=source/variant
    folder.mkdir(exist_ok=True)
    run=read_json(source/'run.json')
    plan=read_json(source/'plan.json')
    assert run['sha256']==plan['sha256'] and run['sha256'][weights.name]==digest(weights)
    assert len(plan['plan'])==len(run['windows'])==30
    save_json(folder/'plan.json',plan)
    model=Classifier() if variant in ('network','paired') else None
    costs=[]
    observations=0
    for i,step in enumerate(plan['plan']):
        window=read_json(source/f'{i:02d}.json')
        assert window['plan']==step
        tracker=ImageTracker(model,adaptive=True)
        if variant=='paired':
            from corroborate import Corroborated
            from optics import lens_from_record
            tracker=Corroborated(model,[lens_from_record(window['calibration'],c) for c in range(6)])
        if variant=='sensitive':tracker.propose.detector.threshold=2
        for k,gray in frames(source,i,window):
            if k<12:continue
            start=time.perf_counter()
            objects=tracker.step(gray)
            elapsed=1000*(time.perf_counter()-start)
            if k>=19:costs.append(elapsed)
            det=tracker.propose.detector
            row=window['rows'][k-12]
            assert 'objects' not in row
            row.update(objects=objects,inference_ms=elapsed,filtered=det.filtered,withheld=det.overload)
            observations+=len(objects)
        save_json(folder/f'{i:02d}.json',window)
        print('clip',i,observations,flush=True)
    record=dict(variant=variant,count=observations,median_ms=float(np.median(costs)),p95_ms=float(np.percentile(costs,95)),
                files={f:digest(ROOT/f) for f in ['approach_score.py','proposals.py','detect.py','monitor.py','range_score.py','corroborate.py']})
    print(record)
    save_json(folder/'run.json',dict(run,inference=record))
    range_score.score(folder,source)
    if variant=='network':
        import sightline
        sightline.exercise()
        sightline.evaluate(folder,source)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('variant',choices=['network','motion','sensitive','paired'])
    args=parser.parse_args()
    evaluate(base,args.variant)
