"""Loopback raw-image/control transaction and unaffected-lock check on the running GPU scene."""
from range_run import launch_capture,plan,save_crop
from types import SimpleNamespace
from sitegeo import ROOT,save_json,read_json,np,llh
from flight import Fleet
from optical_calibration import preset,coefficients
from fisheye_layout import configure
from frame_client import Camera
from live_vision import Vision
from study_images import lens_image
from unittest.mock import patch
import bridge,optics_mcp,threading,http.client,time,zlib,hashlib

out=ROOT/'Results/FrameAPI'
def collect(sub,model,folder,noise):
    hub=bridge.hub
    first=sub.read(55)
    assert first.meta['accepted']==0 and first.meta['settled']
    configure(hub,(135,)*6,25)
    target=plan()[23]
    assert target['subject']=='A320neo' and target['phase']=='taxi'
    start=target['start_s']
    hub.push('replay','fleet',dict(t=1,seconds=start,rate=1))
    fleet=Fleet()
    times=start+np.arange(-2,365)/12
    for name,states in fleet.at(times).items():
        for t,(x,y,z) in zip(times,llh(states[:,:3])):
            hub.push('report',name,dict(t=float(t),lat=float(y),lon=float(x),h=float(z)))
    service=bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler)
    port=service.server_port
    thread=threading.Thread(target=service.serve_forever,daemon=True)
    thread.start()
    vision=hub.vision=Vision(hub,bridge.fleet,model=model,paired_motion=True,isolate_cameras=True)
    vision.start(sub=sub)
    records=[]
    epoch=None
    connections=http.client.HTTPConnection
    def mcp(name,data):
        with patch('optics_mcp.http.client.HTTPConnection',lambda *args,**kw:connections('127.0.0.1',port,timeout=2)):
            return optics_mcp.call(name,data.copy())
    samples=[];stills={}
    def capture(h,pixels,label):
        # The read-only arrays retain their own response buffers. Defer PNG
        # compression until polling completes so the test measures transport.
        stills[label]=h,pixels
    try:
        with Camera('atlas',port) as cam:
            ack=False;before=None
            cutoff=time.perf_counter()+11
            while time.perf_counter()<cutoff:
                try:h,pixels=cam.read(500)
                except RuntimeError:
                    if vision.status=='waiting':time.sleep(.015);continue
                    raise
                v=h['vision'];c=h['calibration']
                if v['seek_stamp']!=1:continue
                if epoch is None:epoch=v['epoch']
                assert epoch==v['epoch'] and c['rejected']==0
                assert 'aircraft' not in c and 'poses' not in c and c['settled']
                lag=1000*(time.perf_counter()-v['captured'])
                state=v['tracks'].get('A320neo',{})
                ids=[(q['camera'],q['track']) for q in state.get('per_lens',[])]
                changed=v['changed_cameras']
                fov=c['cameras']['cam3']['fov']
                records.append(dict(frame=v['frame'],serial=v['serial'],epoch=epoch,phase=v['phase'],fov=fov,changes=changed,
                          warming=v['warming_cameras'],ids=ids,age_ms=lag))
                if v['phase']!='monitoring':continue
                if before is None:
                    assert [j for j,t in ids]==[0,1] and fov==135
                    before=ids
                    capture(h,pixels,'Before')
                    request=dict(id='cam3',**preset('equisolid',95,5,cx=.49,cy=.51))
                    assert mcp('set_calibration',request)==dict(request,kind='calibration')
                if fov==95:
                    assert ids==before
                    np.testing.assert_allclose(c['cameras']['cam3']['k'],coefficients(request),atol=1e-9)
                    assert v['retired_cameras']==[3] and not v['alerts']
                    if not ack:
                        assert v['warming_cameras']==[3]
                        assert not any(o['camera']==3 or 3 in o['support'] for o in v['objects'])
                        capture(h,pixels,'Changed')
                        ack=True
                    elif not v['warming_cameras']:
                        capture(h,pixels,'Settled')
                        break
            else:raise TimeoutError('camera change not observed')
            assert ack
            realized=mcp('vision_calibration',{})
            assert realized['epoch']==epoch and realized['calibration']['cameras']['cam3']['fov']==95
        with Camera('cam3',port) as cam:
            for _ in range(24):
                rec,pixels=cam.read()
                assert pixels.shape==(1024,1024,3)
                assert rec['vision']['epoch']==epoch
                samples.append((cam.serial,rec['vision']['time_s'],1000*(time.perf_counter()-rec['vision']['captured'])))
        assert mcp('reacquire_tracks',dict(epoch=epoch))==dict(requested_epoch=epoch)
        with Camera('cam0',port) as cam:
            for _ in range(15):
                rec,pixels=cam.read()
                if rec['vision']['epoch']==epoch+1:
                    assert rec['vision']['phase']=='warming' and rec['vision']['retired_cameras']==[]
                    break
            else:raise TimeoutError('reset did not apply')
    finally:
        service.shutdown();service.server_close();thread.join()
        vision.close();hub.vision=None
    for label,(h,pixels) in stills.items():
        save_crop(folder/(label+'.png'),pixels)
        save_json(folder/(label+'.json'),dict(header=h,crc=zlib.crc32(pixels)))
    def stats(times):return np.percentile(times,[50,95]).tolist()
    return dict(records=records,latency_ms=dict(atlas=stats([r['age_ms'] for r in records]),single=stats([q[2] for q in samples])),
                samples=samples,measurement_epoch=epoch,reacquired_epoch=rec['vision']['epoch'],
                atlas_skipped=records[-1]['serial']-records[0]['serial']+1-len(records),
                single_skipped=samples[-1][0]-samples[0][0]+1-len(samples))

if __name__=='__main__':
    out.mkdir(exist_ok=True,parents=True)
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('frame_api.py','frame_client.py','verify_frame_api.py','live_vision.py','camera_isolation.py','bridge.py')}
    launch_capture(out,SimpleNamespace(edge=1024,cube=1536,step_hz=12,label='frame',electrons=0),hashes,collect,23)
