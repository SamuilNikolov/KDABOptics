"""Local end-to-end trial for pose-clock monitoring with external circuit inputs."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import hashlib,threading,time
from sitegeo import ROOT,save_json
from range_run import launch_capture
from live_vision import Vision
from pose_client import send_pass
from verify_stream import pct
import bridge

def drive(sub,model,folder,noise):
    vision=Vision(bridge.hub,bridge.fleet,clock='poses',model=model)
    assert vision.publish(sub.read(50),{})['phase']=='awaiting_poses'
    result={}
    lag=[]
    with bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler) as service,ThreadPoolExecutor(max_workers=1) as worker:
        threading.Thread(target=service.serve_forever,daemon=True).start()
        try:
            for seek,label,base,delta in [(1,'nominal',100.,0.),(2,'offset',200.,40.)]:
                job=worker.submit(send_pass,service.server_address,seek,base,delta)
                rows=[]
                deadline=time.perf_counter()+7
                while time.perf_counter()<deadline:
                    row=vision.publish(sub.read(2),sub.stats())
                    if row['seek_stamp']!=seek or row['t'] is None:continue
                    if row['phase']=='paused':
                        # The first sample is held until the 120 ms buffer fills.
                        if row['t']==base+4.5:break
                        continue
                    assert row['time_s']==8.25 and base<=row['t']<=base+4.5
                    rows.append(row)
                    lag.append(row['latency_ms'])
                commands=job.result(timeout=3)
                save_json(folder/(label+'.json'),rows)
                state=bridge.hub.observe()
                assert state['poses']['count']==136*seek and state['rejected']==0
                assert state['pose_time_s']==commands['last']
                assert rows and rows[-1]['t']==commands['last']
                evidence=[r for r in rows if r['phase']=='monitoring' and r['t']>=base+2.15]
                measured=[r for r in evidence if r['tracks']['A320neo']['state']=='measured']
                alerts=[r for r in evidence if 'A320neo' in r['alerts']]
                early=[r for r in rows if r['phase']=='monitoring' and r['t']<base+2.15 and 'A320neo' in r['alerts']]
                assert not early
                summary=dict(commands=commands,frames=len(rows),skips=sum(r['skipped'] for r in rows),
                     measured=len(measured),monitored=len(evidence),active=len(alerts),
                     missing=sum(len(r.get('reports',[]))!=5 for r in evidence),
                     first_at_s=alerts[0]['t']-base-2.15 if alerts else None,
                     available_s=alerts[0]['captured']+alerts[0]['latency_ms']*.001-commands['begin']-2.15 if alerts else None,
                     locked_before=sum(r['phase']=='monitoring' and r['t']<base+2.15 for r in rows))
                result[label]=summary
                print(label,summary,flush=True)
                assert summary['locked_before']>=3 and summary['missing']==0
                assert len(measured)>=12 and ((not alerts) if not delta else len(alerts)>=5)
            bridge.hub.push('replay','fleet',dict(t=3,seconds=12.75,rate=1))
            for _ in range(12):
                row=vision.publish(sub.read(2),sub.stats())
                if row['seek_stamp']==3:break
            assert row['phase']=='awaiting_poses' and not row['tracks'] and not row['alerts']
        finally:service.shutdown()
    return dict(summary=result,latency_ms=pct(lag),release_cleared=True)
if __name__=='__main__':
    folder=ROOT/'Results'/'PoseClock'
    folder.mkdir(exist_ok=True)
    files=['verify_pose_clock.py','pose_client.py','bridge.py','live_vision.py','Sim/Source/KDABOptics/CircuitReplay.cpp']
    hashes={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in files}
    launch_capture(folder,SimpleNamespace(edge=1024,cube=1536,label='standard',electrons=0),hashes,drive,20)
