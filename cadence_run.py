"""Matched sensor frames for a prespecified two-method temporal comparison."""
from range_run import launch_capture,save_crop,pct,weights
from cadence import CadenceTracker
from sitegeo import ROOT,read_json,save_json,np
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import time,hashlib,zlib,shutil
import bridge,runway_pair

out=ROOT/'Results/Cadence'
def schedule():
    tracks=read_json('Data/circuits.json')['tracks']
    clips=[]
    for name,track in tracks.items():
        ev=track['events']
        stages=[('initial',ev['liftoff']+4),('climbing',ev['liftoff']+14),('turn',ev['downwind']-6),
                ('inbound',ev['flare']-18),('short_final',ev['flare']-4),('rollout',ev['touchdown']+10)]
        for phase,v in stages:
            clips.append(dict(subject=name,phase=phase,start_s=(v-track['offset']-2.6)%track['period']))
    return clips

def drive(sub,model,folder,noise):
    frame=sub.read(50)
    runway_pair.configure()
    deadline=time.monotonic()+5
    while not runway_pair.ready(frame.meta,True):
        if time.monotonic()>deadline:raise TimeoutError('camera settling')
        frame=sub.read(2)
    assert not noise
    windows=[]
    all_costs=[]
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending=None
        for idx,spec in enumerate(schedule()):
            bridge.hub.push('replay','fleet',dict(t=idx+1,rate=1,seconds=spec['start_s']))
            baseline=CadenceTracker(model,1)
            extended=CadenceTracker(model,3)
            seen=[]
            rows=[]
            start=time.perf_counter()
            while len(seen)<44:
                if time.perf_counter()-start>8:raise TimeoutError('insufficient frames')
                f=sub.read(2)
                meta=f.meta
                if meta['seek_stamp']!=idx+1:continue
                assert 'aircraft' not in meta and meta['settled'] and meta['loaded_percent']>=99.99
                assert runway_pair.ready(meta,True)
                if not seen:
                    calibration={k:meta[k] for k in ('edge','cube','grid','shutter_ms','cameras','weather')}
                    assert meta['time_s']<spec['start_s']+.4
                assert meta['cameras']==calibration['cameras'] and meta['weather']==calibration['weather']
                # Exact same pixels and frozen network weights. Delay the short
                # history's start so both methods finish warming on sample 21.
                n=len(seen)
                seen.append(dict(t=meta['time_s'],frame=meta['frame'],serial=f.serial,skip=f.skipped))
                if n<14:
                    assert not extended.step(f.bgr)
                    continue
                row=dict(seen[-1])
                f.bgr.flags.writeable=False
                for name,method in ([('one',baseline),('three',extended)] if n%2 else [('three',extended),('one',baseline)]):
                    before=time.perf_counter()
                    hits=method.step(f.bgr)
                    after=time.perf_counter()
                    assert n>=21 or not hits
                    row[name]=dict(objects=hits,cost_ms=1000*(after-before),
                          filtered=method.propose.detector.filtered,withheld=method.propose.detector.overload)
                row['latency_ms']=1000*(time.perf_counter()-f.captured)
                row['crc32']=zlib.crc32(f.bgr)
                rows.append(row)
                if len(rows)==20:
                    if pending:pending.result(timeout=4)
                    pending=worker.submit(save_crop,folder/f'{idx:02d}.png',f.bgr)
            record=dict(plan=spec,calibration=calibration,history=seen[:14],rows=rows)
            save_json(folder/f'{idx:02d}.json',record)
            delta=np.diff([x['t'] for x in seen])
            windows.append(dict(index=idx,**spec,hz=1/float(delta.mean()),max_dt=float(delta.max()),skipped=sum(x['skip'] for x in seen[1:])))
            all_costs.extend(r['latency_ms'] for r in rows[7:])
            print(idx,spec['subject'],spec['phase'],windows[-1]['hz'],flush=True)
        pending.result(timeout=4)
    return dict(windows=windows,latency_ms=pct(all_costs),stats=sub.stats())

def run():
    out.mkdir(exist_ok=True,parents=True)
    if (out/'run.json').exists():raise ValueError('completed cadence trial already present')
    if shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('insufficient capacity')
    args=SimpleNamespace(label='direct',edge=1024,cube=1536,electrons=0)
    sources=[weights,ROOT/'Data/circuits.json',ROOT/'Scripts/optical_finishes.py']+[ROOT/(p+'.py') for p in
        ['cadence','cadence_run','range_run','detect','proposals','runway_pair','monitor','range_score']]
    hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sources}
    save_json(out/'plan.json',dict(plan=schedule(),settings=vars(args),sha256=hashes))
    launch_capture(out,args,hashes,drive,152)
if __name__=='__main__':run()
