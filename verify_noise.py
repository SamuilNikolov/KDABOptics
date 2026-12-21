"""Bounded loopback test of noisy aircraft imagery and evidence, with post-hoc scoring."""
from verify_stream import launch,oracle,pct,tag
from sitegeo import np,read_json,save_json
from flight import Fleet
from study_images import lens_image
from optics import lens_from_record
from proposals import Classifier,ImageTracker
from airframe_pose import posed_hull,animation
from score_motion import project_hull
import bridge,time,argparse,cv2

def measure(sub,log,stem,edge,hz,layered,model):
    paired,base=oracle(sub,log,edge)
    sub.latest=True
    def read_until(check):
        until=time.monotonic()+1.8
        while time.monotonic()<until:
            f=sub.read(1)
            assert 'aircraft' not in f.meta
            if check(f.meta):return f
        raise TimeoutError('no matching frame')
    def noise(i,e,t):
        bridge.hub.push('noise','cam'+str(i),dict(electrons=e,read_e=3 if e else 0,seed=i+100,t=t))
    noise(1,1150,1)
    a=read_until(lambda m:m['cameras']['cam1']['electrons']==1150)
    b=read_until(lambda m:m['frame']>a.meta['frame'])
    sky=[]
    for i in range(6):
        x,y=[lens_image(f.bgr,i)[140:280,180:640] for f in (a,b)]
        sky.append(float(np.std(x.astype('f')-y)))
        for f in (a,b):
            assert f.meta['cameras'][f'cam{i}']['noise_key']==(101+f.meta['frame'] if i==1 else 0)
    assert sky[1]>4 and max(sky[:1]+sky[2:])<1,sky
    report=dict(oracle=paired,noise_pair_std=sky,clips=[])
    trial=0
    for power in [0,8000,1150]:
        for i in range(6):noise(i,power,2+trial)
        for key,center in [('C172P',28.48),('A320neo',11.04)]:
            trial+=1
            bridge.hub.push('replay','fleet',dict(t=trial,rate=1,seconds=center-1.06))
            tracker=ImageTracker(model,adaptive=True)
            history=[]
            rows=[]
            while len(rows)<18:
                f=read_until(lambda m:m['seek_stamp']==trial)
                assert all(c['electrons']==power for c in f.meta['cameras'].values())
                gray=cv2.cvtColor(f.bgr,cv2.COLOR_BGR2GRAY)
                row=dict(frame=f.meta['frame'],t=f.meta['time_s'],calibration=f.meta,skip=f.skipped)
                if len(history)>=7:
                    diff=cv2.min(cv2.absdiff(gray,history[-2]),cv2.absdiff(gray,history[0]))
                    binary=cv2.threshold(diff,8,255,cv2.THRESH_BINARY)[1]
                    row['density']=cv2.countNonZero(binary)/binary.size
                    if model is None:
                        mask=cv2.dilate(binary,tracker.propose.detector.kernel)
                        row['components']=len(cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0])
                history.append(gray)
                if len(history)>7:history.pop(0)
                if model is not None:
                    before=time.perf_counter()
                    row['hits']=tracker.step(f.bgr)
                    row['cost_ms']=1000*(time.perf_counter()-before)
                    row['latency_ms']=1000*(time.perf_counter()-f.captured)
                    row['filtered']=tracker.propose.detector.filtered
                    row['withheld']=tracker.propose.detector.overload
                if len(rows)==12:
                    cv2.imencode('.png',lens_image(f.bgr,0))[1].tofile(stem.with_name(stem.name+f'_{key}_{power}.png'))
                rows.append(row)
            clip=dict(key=key,electrons=power,skipped=sum(x['skip'] for x in rows[1:]),frames=rows[7:])
            report['clips'].append(clip)
            print(key,power,'density',pct([q['density'] for q in rows[7:]]),flush=True)
    save_json(stem.with_suffix('.history.json'),report)
    return dict(oracle=paired,noise_pair_std=sky)

def score(stem,active):
    # This runs only after Unreal has closed. Detector receives no reports,
    # trajectories, evaluation boxes or corresponding identities.
    src=read_json(stem.with_suffix('.history.json'))
    tracks=Fleet()
    out=[]
    for clip in src['clips']:
        key=clip['key']
        rows=clip['frames']
        metrics=dict(key=key,electrons=clip['electrons'],skipped=clip['skipped'],density=pct([x['density'] for x in rows]))
        if active:
            paired=resolved=persistent=multi=0
            for r in rows:
                row=tracks.at(r['t'])[key]
                expected=dict(enu=row[:3],heading_pitch_roll=row[3:])
                spec=tracks.info[key]
                pose=animation(key,spec,r['t']+spec['offset'])
                shape=posed_hull(key,pose['gear'],pose['shaft_deg'])
                good=0
                for i in range(6):
                    box=project_hull(lens_from_record(r['calibration'],i),expected,shape)
                    if box is None or box['partial'] or box['size']<6:continue
                    resolved+=1
                    hits=[x for x in r['hits'] if x['camera']==i and
                          np.linalg.norm(np.subtract(x['center'],box['center']))<=max(4,.45*box['size'])]
                    if hits:paired+=1
                    if any(x['hits']>=3 for x in hits):
                        persistent+=1
                        good+=1
                multi+=good>=2
            metrics.update(projections=resolved,matched=paired,persistent=persistent,multiview_frames=multi,
                           filtered=sum(len(x['filtered']) for x in rows),withheld=sum(len(x['withheld']) for x in rows),
                           inference_ms=pct([x['cost_ms'] for x in rows]),latency_ms=pct([x['latency_ms'] for x in rows]),
                           hits=sum(len(q['hits']) for q in rows))
        else:
            metrics['components']=pct([x['components'] for x in rows])
        out.append(metrics)
        print(metrics)
    path=stem.with_suffix('.json')
    save_json(path,dict(read_json(path),metrics=out))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--track',action='store_true')
    p.add_argument('--tag',type=tag,default='probe')
    p.add_argument('--score-only',action='store_true')
    p.add_argument('--layered',action='store_true')
    a=p.parse_args()
    from sitegeo import ROOT
    stem=ROOT/'Results/Streams'/('noise_'+('layered' if a.layered else 'full')+'_1024_12_cube1536_g2_'+a.tag)
    if not a.score_only:
        model=Classifier() if a.track else None
        if model is not None:model(np.zeros((1,3,24,24),'f'))
        launch(1024,12,a.layered,lambda *args:measure(*args,model),prefix='noise',label=a.tag,cube=1536,grid=2)
    score(stem,a.track)
