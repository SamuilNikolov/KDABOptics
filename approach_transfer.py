"""Test previously frozen strategies at new points in the synthetic circuit.
Run only in a new output folder. No optimization on these runs. The same
RGB is used for both paths. Sensors are fixed for each test.
"""
from range_run import save_crop,launch_capture
from proposals import ImageTracker,weights
from corroborate import Corroborated
from approach_score import digest,base
from concurrent.futures import ThreadPoolExecutor
from optics import lens_from_record
from verify_stream import pct
from types import SimpleNamespace
from sitegeo import ROOT,save_json,read_json,np
import time,zlib,shutil,argparse,bridge,runway_pair,range_score

def plan():
    items=[]
    for key,spec in read_json('Data/circuits.json')['tracks'].items():
        events=spec['events']
        for phase,s in [('departure',events['liftoff']+18),('turn',events['final']+2),
                        ('distant',events['flare']-41),('descent',events['flare']-32),
                        ('inbound',events['flare']-17),('rollout',events['flare']+6)]:
            t=(s-spec['offset']-2.1)%spec['period']
            # Clip duration is checked on actual realized timestamps as well.
            items.append(dict(subject=key,phase=phase,start_s=t))
    return items

def drive(sub,model,folder,noise):
    f=sub.read(50)
    runway_pair.configure(runway_pair.approach)
    if noise:
        for i in range(6):bridge.hub.push('noise',f'cam{i}',dict(t=1,electrons=noise,read_e=3,seed=211+107*i))
    begin=time.perf_counter()
    def ready(m):
        return runway_pair.ready(m,True,runway_pair.approach) and all(c['electrons']==noise for c in m['cameras'].values())
    while not ready(f.meta):
        if time.perf_counter()-begin>6:raise TimeoutError('cameras did not settle')
        f=sub.read(2)
    windows=[]
    latency=[]
    with ThreadPoolExecutor(max_workers=1) as worker:
        future=None
        for i,item in enumerate(plan()):
            bridge.hub.push('replay','fleet',dict(t=i+1,seconds=item['start_s'],rate=1))
            rows={'network':[],'paired':[]}
            start=time.perf_counter()
            for n in range(30):
                while True:
                    if time.perf_counter()-start>8:raise TimeoutError('insufficient images')
                    f=sub.read(2)
                    m=f.meta
                    if m['seek_stamp']==i+1:break
                assert ready(m) and m['settled'] and m['loaded_percent']>=99.99 and not {'aircraft','poses'}&m.keys()
                if n==0:
                    calibration={k:m[k] for k in ('cameras','edge','cube','grid','shutter_ms','weather','layered')}
                    trackers=dict(network=ImageTracker(model,adaptive=True),
                             paired=Corroborated(model,[lens_from_record(calibration,k) for k in range(6)]))
                    assert m['time_s']<item['start_s']+.4
                else:
                    assert all(all(camera[k]==v for k,v in calibration['cameras'][name].items() if k!='noise_key')
                              for name,camera in m['cameras'].items())
                stamp=dict(frame=m['frame'],t=m['time_s'],skip=f.skipped,serial=f.serial,
                           keys=[a['noise_key'] for a in m['cameras'].values()])
                if n==19:
                    stamp['crc']=zlib.crc32(f.bgr)
                    if future:future.result(timeout=3)
                    future=worker.submit(save_crop,folder/f'{i:02d}.png',f.bgr)
                for kind,tr in trackers.items():
                    before=time.perf_counter()
                    objs=tr.step(f.bgr)
                    dt=(time.perf_counter()-before)*1000
                    det=tr.propose.detector
                    rows[kind].append(dict(**stamp,objects=objs,inference_ms=dt,filtered=det.filtered,withheld=det.overload))
                latency.append(1000*(time.perf_counter()-f.captured))
            for kind,data in rows.items():
                save_json(folder/kind/f'{i:02d}.json',dict(plan=item,calibration=calibration,rows=data))
            dt=np.diff([q['t'] for q in data])
            windows.append(dict(index=i,**item,hz=float(1/dt.mean()),max_gap=float(dt.max()),skipped=sum(q['skip'] for q in data[1:])))
            print(i,item['phase'],round(1/dt.mean(),2),windows[-1]['skipped'],flush=True)
        future.result(timeout=3)
    return dict(windows=windows,latency_ms=pct(latency),stats=sub.stats())

def run(noise):
    folder=base/('transfer'+str(noise))
    if folder.exists() or shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('reserved or insufficient space')
    args=SimpleNamespace(label='direct',edge=1024,cube=1536,electrons=noise)
    hashes={p.name:digest(p) for p in [weights,*[ROOT/f for f in ('approach_transfer.py','runway_pair.py',
           'range_score.py','monitor.py','detect.py','corroborate.py','proposals.py','optics.py','Data/circuits.json',
           'Sim/Content/KDABTiles/tileset.json')]]}
    prior=read_json(base/'paired/run.json')
    for k in ('corroborate.py','proposals.py','detect.py','monitor.py','range_score.py'):
        assert hashes[k]==prior['inference']['files'][k]
    for k in ('proposal_weights.npz','tileset.json','circuits.json','runway_pair.py'):assert hashes[k]==prior['sha256'][k]
    record=dict(sha256=hashes,plan=plan(),settings=vars(args))
    folder.mkdir()
    save_json(folder/'plan.json',record)
    for name in ('paired','network'):
        (folder/name).mkdir()
        save_json(folder/name/'plan.json',record)
    launch_capture(folder,args,hashes,drive,156)
    for name in ('paired','network'):
        save_json(folder/name/'run.json',read_json(folder/'run.json'))
        range_score.score(folder/name,folder)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('electrons',type=int,choices=(0,8000))
    run(parser.parse_args().electrons)
