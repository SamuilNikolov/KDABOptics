"""Exercise the synchronized image path using a real local HTTP socket and synthetic frames."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from frame_api import serve,arguments
from frame_client import Camera,unpack
from live_vision import Vision
from stream import Frame
from sitegeo import np,read_json
from study_images import lens_image
import bridge,copy,http.client,json,threading,time,sys

class Isolated(bridge.Handler):
    def do_GET(self):serve(self,bridge.hub.vision)

def run(full=True):
    # The same transport test can run before the main adapter route is enabled.
    service=bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler if full else Isolated)
    port=service.server_port
    thread=threading.Thread(target=service.serve_forever,daemon=True)
    thread.start()
    base=read_json('Results/Intrinsics/run.json')['samples'][0]['meta']
    rig=bridge.hub.vision=Vision(bridge.hub,bridge.fleet,model=lambda x:[])
    n=256
    def advance(i,age=.04):
        frame=copy.deepcopy(base)
        frame.update(edge=n,time_s=i*.1,frame=i*2,settled=False)
        a=np.empty((n*2,n*3,3),'uint8')
        for k in range(6):
            d=frame['cameras'][f'cam{k}']
            d.update(cx=127.5,cy=127.5,ev=11.+i/1000)
            lens_image(a,k)[:]=[i%256,k,255-i%256]
        t=time.perf_counter()
        return rig.publish(Frame(i,0,t-age,t-.005,t,frame,a),{})
    client=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    def read(path='atlas.raw',status=200):
        client.request('GET','/v1/vision/'+path)
        response=client.getresponse()
        payload=response.read()
        assert response.status==status,(response.status,payload[:70])
        return payload
    try:
        read(status=503)
        advance(1)
        frame=read()
        for bad in [b'',frame[:-1],frame+b' ',b'\xff'*8]:
            try:unpack(bad,'atlas')
            except ValueError:pass
            else:raise AssertionError('invalid packet accepted')
        header,atlas=unpack(frame,'atlas')
        assert not atlas.flags.writeable and header['vision']['serial']==1
        for k in range(6):
            with Camera(f'cam{k}',port) as cam:
                h,pixels=cam.read()
                assert np.array_equal(lens_image(atlas,k),pixels) and h['vision']==header['vision']
                assert h['calibration']==header['calibration'] and 'aircraft' not in h['calibration']
                try:cam.read(20)
                except TimeoutError:pass
                else:raise AssertionError('frame repeated')
        read('atlas.raw?after=2',409)
        read('cam7.raw',404)
        for bad in ['wait_ms=-2','wait_ms=1001','after=1&after=2','empty','wait_ms=','cap=5']:
            read('atlas.raw?'+bad,400)
        with ThreadPoolExecutor(max_workers=2) as executor:
            def reader(select):
                with Camera(select,port) as c:
                    c.serial=1
                    return c.read(850)
            pending=[executor.submit(reader,key) for key in ['atlas','cam4']]
            time.sleep(.07)
            assert not any(p.done() for p in pending)
            advance(2)
            for f in pending:
                h,a=f.result(timeout=1.)
                assert h['vision']['serial']==2 and a[0,0,0]==2
        if full:
            import optics_mcp
            conn=http.client.HTTPConnection
            with patch('optics_mcp.http.client.HTTPConnection',lambda *a,**kw:conn('127.0.0.1',port,timeout=2)):
                check=optics_mcp.call('vision_calibration',{})
                assert check['serial']==2 and check['calibration']['frame']==4
        def tick():
            for i in range(3,43):
                advance(i)
                time.sleep(.006)
        producer=threading.Thread(target=tick)
        producer.start()
        observed=0
        with Camera('atlas',port) as cam:
            while cam.serial<42:
                h,a=cam.read()
                assert h['calibration']['cameras']['cam2']['ev']==11.+cam.serial/1000
                for k in range(6):
                    assert np.all(lens_image(a,k)[::6,::6]==[cam.serial,k,255-cam.serial])
                observed+=1
        producer.join()
        assert observed>=3
        advance(43,2)
        read(status=503)
        print('PASS concurrent transactions',observed,'full',full)
    finally:
        client.close();rig.close();service.shutdown();service.server_close();thread.join()
        bridge.hub.vision=None
if __name__=='__main__':run('--isolated' not in sys.argv)
