"""Local video checks with in-memory frames and an ephemeral loopback adapter."""
import ctypes as ct
import json,struct,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from stream import Frame,Subscriber,MAGIC,SINGLE_MAGIC,WINDOW_MAGIC,HEADER,OFFSET,layout
from live_vision import Vision
from monitor import Monitor
from sitegeo import origin
from optics import lens_from_record

def test_frame(n=0,delta=0.):
    lens=dict(cx=127.5,cy=127.5,k=[0.]*4,fov=190.,focal_override_px=0,
              enu=[0,0,0],forward=[0,1,0],right=[1,0,0],up=[0,0,1])
    meta=dict(frame=n,edge=256,seek_stamp=-1,layered=False,time_s=n*.05+delta,weather={},settled=True,
              running=True,rate=1,cameras={f'cam{i}':lens for i in range(6)})
    now=time.perf_counter()
    return Frame(n+1,0,now,now,now,meta,np.zeros((512,768,3),np.uint8))

class LocalReadback(unittest.TestCase):
    def setUp(self):
        self.stride=OFFSET+768*512*4
        self.buf=ct.create_string_buffer(HEADER+2*self.stride)
        self.header=[MAGIC,768,512,self.stride,OFFSET,8888,1]
        struct.pack_into('<8s6I',self.buf,0,*self.header)
        region=SimpleNamespace(ptr=ct.addressof(self.buf),size=len(self.buf),close=lambda:None)
        with patch('stream.MappedView',return_value=region):
            self.reader=Subscriber(8888)
        self.addCleanup(self.reader.close)
    def put(self,n):
        m=json.dumps(test_frame(n).meta).encode()
        slot=HEADER+(n%2)*self.stride
        now=time.perf_counter()
        struct.pack_into('<QII2d',self.buf,slot,2*n,len(m),n,now,now)
        ct.memmove(ct.addressof(self.buf)+slot+64,m,len(m))
        ct.memset(ct.addressof(self.buf)+slot+OFFSET,n,768*512*4)
        struct.pack_into('<Q',self.buf,32,n)
        return slot
    def test_layout(self):
        for i,bad in enumerate([b'bad',750,400,2,9000,5555,0]):
            vals=self.header.copy()
            vals[i]=bad
            with self.assertRaises(ValueError):layout(struct.pack('<8s6I',*vals),8888)
    def test_fhd_layout(self):
        def header(e):
            return struct.pack('<8s6I',MAGIC,e*3,e*2,OFFSET+24*e*e,OFFSET,8888,1)
        self.assertEqual(layout(header(1920),8888)[:2],(5760,3840))
        for e in [1537,1919,1921,3840]:
            with self.assertRaises(ValueError):layout(header(e),8888)
    def test_single_layout(self):
        def header(w,h,magic=SINGLE_MAGIC):
            return struct.pack('<8s6I',magic,w,h,OFFSET+4*w*h,OFFSET,8888,1)
        self.assertEqual(layout(header(3840,3840),8888),(3840,3840,OFFSET+58982400))
        self.assertEqual(layout(header(3840,2160,WINDOW_MAGIC),8888),(3840,2160,OFFSET+33177600))
        for bad in (header(3840,3840,WINDOW_MAGIC),header(3840,2159,WINDOW_MAGIC),
                    header(1920,1080,WINDOW_MAGIC),header(3840,2160,MAGIC)):
            with self.assertRaises(ValueError):layout(bad,8888)
        for bad in (header(3840,3840,MAGIC),header(1920,1920),header(3840,2160),
                    header(11520,7680),header(5760,3840),header(0,0)):
            with self.assertRaises(ValueError):layout(bad,8888)
    def test_single_eye_reader(self):
        # Exercise real copying on a small stand-in after testing full-size headers above.
        self.reader.width=self.reader.height=self.reader.edge=256
        self.reader.single_eye=True
        slot=self.put(1)
        with self.assertRaisesRegex(ValueError,'camera zero'):
            self.reader.read(0)
        self.assertEqual(self.reader.last,0)
        for i in (1,2):
            slot=self.put(i)
            meta=test_frame(i).meta
            meta.update(active_sensors=1,cameras=dict(cam0=meta['cameras']['cam0']))
            m=json.dumps(meta).encode()
            struct.pack_into('<I',self.buf,slot+8,len(m))
            ct.memmove(ct.addressof(self.buf)+slot+64,m,len(m))
            frame=self.reader.read(0,first_eye_only=i==2)
            self.assertEqual(frame.bgr.shape,(256,256,3))
            self.assertTrue(np.all(frame.bgr==i))
    def test_first_eye_copy(self):
        slot=self.put(1)
        data=np.frombuffer(self.buf,np.uint8,count=768*512*4,offset=slot+OFFSET).reshape(512,768,4)
        data[:256,:256,:3]=[7,3,8]
        f=self.reader.read(0,first_eye_only=True)
        data[:]=0
        self.assertEqual(f.bgr.shape,(256,256,3))
        self.assertTrue(np.all(f.bgr==[7,3,8]))
        self.put(2)
        self.assertEqual(self.reader.read(0).bgr.shape,(512,768,3))
    def test_pair_preserves_apertures(self):
        from tower import tower_eyes
        slot=self.put(1)
        data=np.frombuffer(self.buf,np.uint8,count=768*512*4,offset=slot+OFFSET).reshape(512,768,4)
        data[:256,:256,:3]=[7,3,8]
        data[56:200,256:512,:3]=[33,22,11]
        with self.assertRaises(ValueError):
            self.reader.read(0,first_eye_only=True,top_pair_only=True)
        f=self.reader.read(0,top_pair_only=True)
        data[:]=0
        self.assertEqual(f.bgr.shape,(256,512,3))
        f.meta['cameras']={'cam0':{'height':256},'cam1':{'height':144}}
        left,right=tower_eyes(f)
        self.assertTrue(np.all(left==[7,3,8]))
        self.assertEqual(right.shape,(144,256,3))
        self.assertTrue(np.all(right==[33,22,11]))
    def test_active_window_rows(self):
        from rooftop_trials import get_eye
        self.reader.width=self.reader.edge=256
        self.reader.height=144
        self.reader.single_eye=self.reader.window=True
        slot=self.put(1)
        meta=test_frame(1).meta
        meta.update(active_sensors=1,cameras=dict(cam0=dict(meta['cameras']['cam0'],height=144)))
        raw=json.dumps(meta).encode()
        struct.pack_into('<I',self.buf,slot+8,len(raw))
        ct.memmove(ct.addressof(self.buf)+slot+64,raw,len(raw))
        data=np.frombuffer(self.buf,np.uint8,count=256*144*4,offset=slot+OFFSET).reshape(144,256,4)
        data[:,:,0]=np.arange(144)[:,None]
        f=self.reader.read(0,first_eye_only=True)
        data[:]=0
        self.assertEqual(f.row_offset,56)
        self.assertEqual(f.bgr.shape,(144,256,3))
        self.assertIs(get_eye(f,0),f.bgr)
        np.testing.assert_array_equal(f.bgr[:,127,0],np.arange(144))
        f.meta['cameras']['cam0']['height']=142
        with self.assertRaises(ValueError):get_eye(f,0)
    def test_backpressure_and_ownership(self):
        self.put(1)
        frame=self.reader.read(0)
        self.put(2)
        self.put(3)
        latest=self.reader.read(0)
        self.assertEqual(latest.skipped,1)
        self.assertTrue(np.all(frame.bgr==1) and np.all(latest.bgr==3))
        with self.assertRaises(TimeoutError):self.reader.read(0)
        struct.pack_into('<I',self.buf,28,0)
        with self.assertRaises(EOFError):self.reader.read(0)
    def test_ordered_burst(self):
        self.reader.latest=False
        self.put(1)
        self.put(2)
        self.assertEqual([self.reader.read(0).serial for _ in range(2)],[1,2])
        for n in (3,4,5):self.put(n)
        # With only two slots, n=3 is unrecoverable. Count only that gap.
        a,b=self.reader.read(0),self.reader.read(0)
        self.assertEqual((a.serial,a.skipped,b.serial,b.skipped),(4,1,5,0))
        self.assertTrue(np.all(a.bgr==4) and np.all(b.bgr==5))
    def test_guard_changed_during_copy(self):
        import cv2
        convert=cv2.cvtColor
        slot=self.put(1)
        def tear(*a):
            result=convert(*a)
            struct.pack_into('<Q',self.buf,slot,3)
            return result
        with patch('stream.cv2.cvtColor',tear):
            with self.assertRaises(TimeoutError):self.reader.read(0)
        self.assertEqual(self.reader.last,0)
        self.assertEqual(self.reader.retries,1)
        with self.assertRaises(TimeoutError):self.reader.read(0)
        self.put(2)
        self.assertEqual(self.reader.read(0).skipped,1)
    def test_invalid_metadata(self):
        for off,fmt,value in [(8,'I',OFFSET),(12,'I',200),(16,'d',1e12)]:
            slot=self.put(1)
            struct.pack_into('<'+fmt,self.buf,slot+off,value)
            with self.assertRaises(ValueError):self.reader.read(0)
            self.assertEqual(self.reader.last,0)

class VisionState(unittest.TestCase):
    def test_pose_clock(self):
        lookups=[]
        hub=SimpleNamespace(align_reports=lambda t,s:lookups.append(t) or {})
        v=Vision(hub,['C172P'],clock='poses',model=lambda x:[])
        self.assertEqual(v.publish(test_frame(),{})['phase'],'awaiting_poses')
        for i in range(11):
            f=test_frame(i)
            f.meta.update(pose_time_s=150+i*.05,rate=0)
            row=v.publish(f,{})
        self.assertEqual(lookups,[150+i*.05 for i in range(7,11)])
        self.assertEqual(row['phase'],'visual_only')
        self.assertEqual(v.publish(f,{})['phase'],'paused')
        self.assertEqual(len(lookups),4)
        v.state.last_capture-=1
        self.assertEqual(v.publish(f,{})['phase'],'paused')
        f.meta['pose_time_s']+=.05
        self.assertEqual(v.publish(f,{})['phase'],'warming')
        self.assertEqual(v.state.epoch,2)
        self.assertEqual(v.publish(test_frame(),{})['phase'],'awaiting_poses')
        self.assertEqual(v.state.epoch,3)
        f.meta['poses']={}
        with self.assertRaises(ValueError):v.publish(f,{})
    def test_temporal_stride_causality(self):
        from cadence import CadenceTracker
        from proposals import ImageTracker
        a=CadenceTracker(None,1)
        b=ImageTracker(None,adaptive=True)
        c=CadenceTracker(None,3)
        for i in range(39):
            rgb=np.full((512,768,3),i,np.uint8)
            rgb[80:88,20+4*i:28+4*i]=200
            self.assertEqual(a.step(rgb),b.step(rgb))
            observed=c.step(rgb)
            self.assertIs(c.propose,c.lanes[i%3])
            if i<21:self.assertFalse(observed)
            else:
                self.assertEqual([int(q[0,0]) for q in c.propose.history],list(range(i-21,i+1,3)))
                self.assertEqual(len(observed),1)
                self.assertEqual(observed[0]['hits'],i-20)
                self.assertEqual(observed[0]['center'],[23.5+4*i,83.5])
    def test_interleaved_histories(self):
        for stride in (1,2,3):
            lookups=[]
            hub=SimpleNamespace(align_reports=lambda t,s:lookups.append(t) or {})
            v=Vision(hub,['C172P'],model=lambda x:[],history_stride=stride)
            for i in range(stride*7+4):
                row=v.publish(test_frame(i),{})
                self.assertEqual(row['phase'],'warming' if i<stride*7 else 'visual_only')
                self.assertEqual(row['warmup_frames'],stride*7)
                self.assertEqual(row['history_stride'],stride)
            self.assertEqual(len(lookups),4)
            v.reacquire(row['epoch'])
            self.assertEqual(v.publish(test_frame(i+1),{})['phase'],'warming')
            self.assertEqual(sum(len(lane.history) for lane in v.state.tracker.lanes),1)
        with self.assertRaises(ValueError):Vision(hub,['C172P'],model=lambda x:[],history_stride=4)
    def setUp(self):
        self.v=Vision(SimpleNamespace(align_reports=lambda t,s:{}),['C172P'],model=lambda x:[])
    def test_stream_privacy(self):
        f=test_frame()
        f.meta['aircraft']={}
        with self.assertRaises(ValueError):self.v.publish(f,{})
    def test_sensor_noise(self):
        for i in range(12):
            f=test_frame(i)
            f.meta['cameras']['cam2']=dict(f.meta['cameras']['cam2'],electrons=5000,read_e=4,noise_key=i)
            row=self.v.publish(f,{})
            self.assertEqual(row['epoch'],1)
        self.assertEqual(row['phase'],'visual_only')
        f=test_frame(12)
        f.meta['cameras']['cam2']=dict(f.meta['cameras']['cam2'],electrons=8000,read_e=4,noise_key=12)
        self.assertEqual(self.v.publish(f,{})['epoch'],2)
    def test_reacquire(self):
        v=self.v
        for i in range(10):row=v.publish(test_frame(i),{})
        self.assertEqual(row['phase'],'visual_only')
        self.assertEqual(v.reacquire(1),dict(requested_epoch=1))
        with self.assertRaises(ValueError):v.reacquire(1)
        row=v.publish(test_frame(10),{})
        self.assertEqual((row['epoch'],row['phase']),(2,'warming'))
        self.assertEqual(row['seek_stamp'],-1)
        with self.assertRaises(ValueError):v.reacquire(1)
        row=v.publish(test_frame(11,delta=.4),{})
        self.assertEqual(row['epoch'],3)
        row=v.publish(test_frame(1),{})
        self.assertEqual(row['epoch'],4)
        with patch('live_vision.time.perf_counter',return_value=row['captured']+2):
            self.assertEqual(v.snapshot()['status'],'stale')
            with self.assertRaises(ValueError):v.reacquire(4)
    def test_zero_range_after_lock(self):
        lens=lens_from_record(test_frame().meta,0)
        monitor=Monitor(['C172P'],acquisition=3)
        views=[lens,lens]
        detections=[dict(camera=i,track=i,center=[127.5,127.5]) for i in range(2)]
        for t in range(4):
            p=dict(lon=origin[0],lat=origin[1]+(.001 if t<3 else 0),h=origin[2],t=t)
            row=monitor.step(t,views,detections,{'C172P':p})
        self.assertEqual(row['C172P']['state'],'undefined_bearing')
        self.assertIsNone(row['C172P']['angle_deg'])
    def test_mcp_and_http_reset(self):
        import threading,http.client,bridge,optics_mcp
        from contextlib import ExitStack
        v=self.v
        v.publish(test_frame(),{})
        real=http.client.HTTPConnection
        with ExitStack() as stack:
            server=stack.enter_context(bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            stack.callback(server.shutdown)
            stack.enter_context(patch.object(bridge.hub,'vision',v))
            stack.enter_context(patch.object(http.client,'HTTPConnection',lambda *args,**kw:real(*server.server_address,timeout=2)))
            def call(epoch):return optics_mcp.call('reacquire_tracks',{'epoch':epoch})
            self.assertEqual(call(1),{'requested_epoch':1})
            with self.assertRaises(ValueError):call(1)
            v.publish(test_frame(1),{})
            with self.assertRaises(ValueError):call(1)
            self.assertEqual(optics_mcp.call('vision_frame',{})['latest']['epoch'],2)
            self.assertEqual(optics_mcp.call('vision_alerts',{})['events'],[])
    def test_separate_persistence_channels(self):
        v=self.v
        def observations(_):
            v.state.tracker.i+=1
            return [dict(camera=i,track=i,center=[127.5,127.5],hits=8,score=.9) for i in range(2)]
        v.state.tracker.step=observations
        def lookup(t,seek):
            if t>=1.:return {}
            return {'C172P':dict(t=t,lon=origin[0]+(.0001 if t>=.8 else 0.),lat=origin[1]+.001,h=origin[2])}
        v.hub.align_reports=lookup
        v.publish(test_frame(0),{})
        history=[v.publish(test_frame(i),{}) for i in range(1,25)]
        self.assertEqual([q['frame'] for q in history if q['alerts']],[18,19])
        self.assertEqual([q['frame'] for q in history if q['missing']],[22,23,24])
        self.assertEqual([e['kind'] for e in v.events],['angular_disagreement','visual_without_report'])
        v.reacquire(1)
        fresh=v.publish(test_frame(25),{})
        self.assertEqual(len(v.events),2)
        self.assertFalse(fresh['alerts'] or fresh['missing'] or fresh['tracks'])

if __name__=='__main__':unittest.main()
