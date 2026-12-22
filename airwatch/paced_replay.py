"""Wall-paced single-eye video replay with a one-frame queue and explicit drop accounting."""
import argparse
import json
from hashlib import sha256
import platform
from time import perf_counter,sleep

import cv2
import numpy as np

from .geometry import unit
from .infer import Network
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .recordings import Recording,evaluation_labels
from .run import Analyzer
from .score import table
from .shape import motion_option
from .sensor_delta import validate_clock
from .weather_data import ROOT


def lost(i,pattern):
    if pattern=='steady':
        return False
    if pattern=='periodic':
        return i%5==4
    if pattern=='burst':
        return 48<=i%90<60
    raise ValueError('unknown loss pattern')


def paced(rec,engine,video,pattern,clock=perf_counter,wait=sleep):
    """Decode in source order. Discard stale results before inference, never after."""
    period = 1/30
    start = clock()
    for i,t in enumerate(rec.scene):
        due = start+i*period
        while (delay:=due-clock())>0:
            wait(delay)
        before = clock()
        if not video.grab():
            raise IOError(f'early video end at {i}')
        after = clock()
        slot = dict(frame=i,scene_s=float(t),queue_ms=(before-due)*1000,grab_ms=(after-before)*1000)
        if lost(i,pattern):
            yield dict(slot,status='injected'),[]
            continue
        if after>=due+period and i+1<len(rec.scene):
            yield dict(slot,status='stale'),[]
            continue
        ok,frame = video.retrieve()
        if not ok:
            raise IOError(f'failed to decode frame {i}')
        decoded = clock()
        observations = engine.step({0:rec.crop(frame)},float(t))
        end = clock()
        yield dict(slot,status='processed',retrieve_ms=(decoded-after)*1000,
                   compute_ms=(end-decoded)*1000,age_ms=(end-due)*1000,
                   late=end>due+period),observations


def evaluate(samples,truth,eye):
    """The vision stage has finished before this function receives any labels."""
    if len(samples)!=len(truth['visible']) or not truth['visible'].all():
        raise ValueError('expected fully visible stepped trial')
    rays = unit(truth['state'][:,:3]-eye)
    result = []
    for i,(slot,obs) in enumerate(samples):
        if slot['frame']!=i:
            raise ValueError('missing or reordered exposure')
        row = dict(slot,decision='dropped')
        if slot['status']=='processed':
            row['decision'] = 'missed'
            d = [np.linalg.norm(o['center_px']-truth['center'][i])/truth['size'][i,0] for o in obs]
            if d and min(d)<.25:
                matched = obs[int(np.argmin(d))]
                label = matched['visual_model']
                row.update(track=matched['track'],prediction=label,
                           decision='abstained' if not label else 'correct' if label==truth['model'] else 'wrong',
                           angle_deg=float(np.degrees(np.arccos(np.clip(rays[i]@unit(matched['ray_enu']),-1,1)))))
        result.append(row)
    return result


def summary(rows):
    keep = [r for r in rows if r['status']=='processed']
    if not keep:
        raise ValueError('no processed frames')
    counts = {k:sum(r['decision']==k for r in keep) for k in ('correct','wrong','abstained','missed')}
    drops = {k:sum(r['status']==k for r in rows) for k in ('injected','stale')}
    if sum(counts.values())+sum(drops.values())!=len(rows):
        raise ValueError('inconsistent replay events')
    angles = [r['angle_deg'] for r in keep if 'angle_deg' in r]
    metrics = dict(slots=len(rows),processed=len(keep),**drops,**counts,
                   on_time_correct=sum(not r['late'] and r['decision']=='correct' for r in keep),
                   late=sum(r['late'] for r in keep),located=len(angles),
                   angle95_deg=round(float(np.percentile(angles,95)),6) if angles else None)
    for name in ('age_ms','compute_ms'):
        for q in (50,95,99):
            metrics[name+str(q)] = round(float(np.percentile([r[name] for r in keep],q)),3)
    return metrics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--actors',nargs='+',choices=AIRFRAMES,default=AIRFRAMES)
    p.add_argument('--phases',nargs='+',choices=PASSES,default=PASSES)
    p.add_argument('--coats',nargs='+',choices=COATS,default=COATS)
    p.add_argument('--patterns',nargs='+',choices=('steady','periodic','burst'),default=['steady'])
    p.add_argument('--edge',type=int,choices=(1280,1536,1920),default=1920)
    p.add_argument('--backend',choices=('cpu','opencv','coreml'),default='cpu')
    p.add_argument('--threads',type=int,choices=(1,2),default=1)
    p.add_argument('--bridge-gaps',action='store_true',help='test constrained camera gap association')
    p.add_argument('--retry-gap',action='store_true',help='allow one retry after an empty first exposure')
    p.add_argument('--sustain',action='store_true',help='test sustained margins after three seconds')
    motion_option(p)
    a = p.parse_args()
    if a.retry_gap and not a.bridge_gaps:
        p.error('--retry-gap requires --bridge-gaps')
    if not a.name.isidentifier() or any(len(v)!=len(set(v)) for v in (a.actors,a.phases,a.coats,a.patterns)):
        p.error('use a new local name and unique trial selections')
    paths = [(actor,phase,coat,verify(setup(actor,phase,coat,1,True,a.edge)))
             for actor in a.actors for phase in a.phases for coat in a.coats]
    weights = [ROOT/model/file for model,file in [('Robust811','detail.onnx'),('Edge811','mask.onnx'),
               ('TrafficMix811','outline.onnx'),('Standard811','mask.onnx'),('Standard811','outline.onnx')]]
    cv2.setNumThreads(a.threads)
    net = Network(weights[0],backend=a.backend)
    settings = dict(vars(a),platform=platform.system(),arch=platform.machine(),providers=net.providers,
                    opencv=cv2.__version__,numpy=np.__version__,
                    hashes={f.relative_to(ROOT).as_posix():sha256(f.read_bytes()).hexdigest() for f in weights})
    if a.motion_scale is None:
        settings.pop('motion_scale')
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    (folder/'params.json').write_text(json.dumps(settings,indent=2),encoding='utf8')
    reports = []
    for k,(actor,phase,coat,path) in enumerate(paths):
        rec = Recording(path)
        validate_clock(rec.scene,rec.serials)
        if rec.fps!=30 or rec.lenses[0].w!=a.edge:
            raise ValueError('unexpected sensor or frame rate')
        patterns = a.patterns[k%len(a.patterns):]+a.patterns[:k%len(a.patterns)]
        for pattern in patterns:
            engine = Analyzer(rec.lenses,net,segment=weights[1],outline=weights[2],sweep='rank',
                              crop_mode='polarity',history_s=6,pair=weights[3:],recheck=True,
                              clutter_check=True,reference_gates=True,startup_margin=True,retain=True,
                              bridge_gaps=a.bridge_gaps,sustain=a.sustain,retry_gap=a.retry_gap,
                              motion_scale=a.motion_scale)
            video = cv2.VideoCapture(str(path/'Live.mp4'))
            if not video.isOpened():
                raise IOError('video unavailable')
            try:
                samples = list(paced(rec,engine,video,pattern))
            finally:
                video.release()
            rows = evaluate(samples,evaluation_labels(rec),rec.lenses[0].eye)
            table(folder/f'{actor}_{phase}_{coat}_{pattern}.csv',rows)
            report = dict(actor=actor,phase=phase,coat=coat,pattern=pattern,**summary(rows))
            reports.append(report)
            print(report,flush=True)
    table(folder/'summary.csv',reports)


if __name__=='__main__':
    main()
