"""Small offline regressions. No Unreal, recordings, network or training required."""
import importlib.util
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from optics import lens_from_record
from sitegeo import llh,runways
from .compare import Reports,Compare
from .geometry import direction,intersection,triangulate,unit,describe,incompatible
from .shape import Shape,descriptor
from .infer import Network,Box,Tracker,Track
from .run import Analyzer,external,calibration_key,LocalReports
from .recordings import read
from .refine import Refiner


SPEC = Path(__file__).with_name('micaplex_8deg.json')


def observation(n,deg=0):
    a = np.radians(deg)
    return dict(track=n,ray_enu=[np.sin(a),np.cos(a),0],eye_enu=[0.,0.,0.])


def packet(t,point):
    lon,lat,h = llh(point)
    return dict(id='one',t=t,lon=float(lon),lat=float(lat),h=float(h))


class ReportTest(unittest.TestCase):
    def test_bracket(self):
        r = Reports()
        r.add(packet(1,[0,100,0]))
        r.add(packet(1.4,[4,100,0]))
        r.add(packet(2,[6,100,0]))
        np.testing.assert_allclose(r.at(1.2)['one'],[2,100,0],atol=1e-6)
        for t in [.2,1.6,2.2]:
            self.assertEqual(r.at(t),{})
        for bad in [dict(t=2),dict(h=float('nan')),dict(t=True),dict(lat=92)]:
            with self.assertRaises(ValueError):
                r.add(dict(packet(5,[0,0,0]),**bad))

    def test_loopback(self):
        r = LocalReports(0,.5)
        with r.sock, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
            for message in (b'bad packet',json.dumps(packet(1,[0,8,0])).encode()):
                sender.sendto(message,r.sock.getsockname())
            import select
            self.assertTrue(select.select([r.sock],[],[],1)[0])
            r.poll()
            if not r.at(1):
                select.select([r.sock],[],[],1)
                r.poll()
            self.assertEqual(r.rejected,1)
            self.assertIn('one',r.at(1))

    def test_persistence(self):
        c = Compare()
        def status(t,reports):
            return c.step(t,[observation(1)],reports)[0]['status']
        for i in range(4):
            s = status(i*.05,dict(one=[0,100,0]))
        self.assertEqual(s,'within_angular_gate')
        self.assertEqual(status(.21,dict(one=[0,500,0])),'within_angular_gate')
        for t,s in zip([.25,.3,.35],['pending','pending','angular_disagreement']):
            self.assertEqual(status(t,dict(one=[10,100,0],other=[0,100,0])),s)
        self.assertEqual(status(.4,{}),'missing_report')
        self.assertEqual(status(.5,dict(one=[10,100,0])),'pending')
        self.assertEqual(status(2,dict(one=[10,100,0])),'unassociated')
        with self.assertRaises(ValueError):
            status(2,{})

    def test_crossing(self):
        c = Compare()
        for i in range(12):
            out = c.step(i/30,[observation(1),observation(2,.01)],{'A':[0,120,0]})
            self.assertFalse(any(r['report_id'] for r in out))
        c = Compare()
        for i in range(12):
            out = c.step(i/30,[observation(1)],dict(A=[0,120,0],B=[0,600,0]))
            self.assertIsNone(out[0]['report_id'])


class OpticsTest(unittest.TestCase):
    def setUp(self):
        self.lens = lens_from_record(read(SPEC),0,True)

    def test_geometry(self):
        np.testing.assert_allclose(direction([1,0,0]),[90,0])
        p = np.array([0,1000,130.])
        for baseline in (.12,200):
            eyes = np.array([[0,0,10],[baseline,0,10]])
            value = triangulate(eyes,p-eyes)
            if baseline<1:
                self.assertIsNone(value)
            else:
                np.testing.assert_allclose(value,p,atol=1e-7)
        start,along,_ = runways['07L']
        delta = start+1200*along-self.lens.eye
        self.assertAlmostEqual(intersection(self.lens.eye,unit(delta),'07L'),np.linalg.norm(delta))
        self.assertIsNone(intersection(self.lens.eye,along,'07L'))

    def test_uncertain_id(self):
        tr = Track(1)
        def push(t,probs):
            tr.push(t,Box(self.lens.center,self.lens.center,148,34,np.array(probs),np.zeros(3)))
        for i in range(5):
            push(i*.1,[.1,.2,.3,.2,.1])
        self.assertIsNone(describe(tr,self.lens)['metric'])
        for i in range(20):
            push(1+i*.1,[0.,0.,0.,.47,.49])
        o = describe(tr,self.lens)
        self.assertIsNone(o['model'])
        self.assertEqual(o['family'],'narrowbody_jet')
        self.assertEqual(o['metric']['span_m'],35.8)
        self.assertIsNone(o['metric']['ground_speed_mps'])

    def test_reference_width_and_motion(self):
        from .recheck import moving
        tr = Track(4)
        scores = np.array([0.,.96,.04,0.,0.])
        for i in range(6):
            tr.push(i*.1,Box(self.lens.center,self.lens.center,68,14,scores,np.zeros(3)))
        for flags in ({},dict(shape_only=True,shape_result=(scores,6))):
            a = describe(tr,self.lens,**flags)
            b = describe(tr,self.lens,gate_scale=1280/1536,**flags)
            self.assertEqual(a['visual_model'],'DA42')
            self.assertIsNone(b['visual_model'])
            self.assertEqual(a['ray_enu'],b['ray_enu'])
            self.assertEqual(b['width_px'],68)
        samples = [(i/30,.44*i,0.,68.) for i in range(6)]
        self.assertTrue(moving(samples))
        self.assertFalse(moving(samples,1280/1536))

    def test_retention_tracks_current_candidate(self):
        tr = Track(42)
        scores = np.array([0.,.56,.44,0.,0.])
        for i in range(6):
            tr.push(i*.1,Box(self.lens.center,self.lens.center,108,18,scores,np.zeros(3)))
        def decision(label):
            return describe(tr,self.lens,shape_only=True,shape_result=(scores,6),retain=label)
        self.assertIsNone(decision(None)['visual_model'])
        self.assertIsNone(decision('DA62')['visual_model'])
        self.assertTrue(decision('DA42')['retained'])
        self.assertEqual(decision('DA42')['visual_model'],'DA42')
        self.assertIsNotNone(decision('DA42')['metric'])
        scores[1:3] = [.54,.46]
        self.assertIsNone(decision('DA42')['visual_model'])

    def test_span_fit_and_projection_reuse(self):
        from . import geometry
        from unittest.mock import Mock
        lens = Mock(wraps=self.lens)
        for k in ('f','eye','w','h'):
            setattr(lens,k,getattr(self.lens,k))
        tr = Track(9)
        for i in range(40):
            p = self.lens.center+np.array([i*.2,i*.1])
            tr.push(i*.05,Box(p,p,130+i,32,np.eye(5)[2],np.array([i,0.,0.])))
        with patch.object(geometry,'fit',wraps=geometry.fit) as fit:
            result = describe(tr,lens)
            self.assertEqual(fit.call_count,2)
        self.assertEqual(lens.rays.call_count,1)
        self.assertEqual(result['size_range_m'],result['metric']['range_m'])
        self.assertEqual(result['metric']['method'],'frontal_span')
        lens.rays.reset_mock()
        describe(tr,lens,runway='07L')
        self.assertEqual(lens.rays.call_count,2)
        self.assertEqual(lens.rays.call_args.args[0].shape,(40,2))
        # A long gap leaves fewer than three usable span samples.
        tr.push(4.55,tr.history[-1][1])
        self.assertIsNone(describe(tr,lens)['metric'])

    def test_camera_epoch(self):
        meta = read(SPEC)
        key = calibration_key(meta)
        meta['cameras']['cam0'].update(noise_key=7,format_t=1)
        self.assertEqual(key,calibration_key(meta))
        meta['cameras']['cam0']['f_px'] += 1
        self.assertNotEqual(key,calibration_key(meta))
        with patch.object(cv2,'VideoCapture') as cap:
            video = cap.return_value
            video.get.return_value = 30
            video.read.side_effect = [(True,None),(True,None),(False,None)]
            one,two = list(external('clip',SPEC,10))
            self.assertIs(one[3],two[3])
            self.assertAlmostEqual(two[1],10+1/30)
            video.release.assert_called_once()

    def test_no_static_clutter(self):
        a = Analyzer({0:self.lens},None)
        frame = np.zeros((720,1280,3),'u1')
        for t in (0,.12,.24,.32):
            self.assertFalse(a.step({0:frame},t))
        with self.assertRaises(ValueError):
            a.step({0:frame},.32)
        with self.assertRaises(ValueError):
            a.step({0:frame[:500]},.45)

    def test_track_expiry(self):
        tracker = Tracker()
        box = Box(np.zeros(2),np.zeros(2),100,20,np.array([1.,0,0,0,0]),np.zeros(3))
        for i in range(3):
            confirmed = tracker.step(i*.03,[box])
        self.assertEqual(confirmed[0].ident,1)
        self.assertEqual(tracker.step(.65,[box]),[])
        self.assertEqual(tracker.tracks[0].ident,2)

    def test_weights(self):
        x = np.random.default_rng(8).standard_normal((11,2,56,96),dtype='f')
        net = Network(backend='opencv')
        a = net(x)
        self.assertEqual(a.shape,(11,15))
        self.assertTrue(np.isfinite(a).all())
        np.testing.assert_allclose(a[:1],net(x[:1]),atol=1e-5)
        if importlib.util.find_spec('onnxruntime'):
            np.testing.assert_allclose(a,Network(backend='cpu')(x),atol=4e-5,rtol=1e-4)
        self.assertEqual(Refiner().weights.shape,(1296,5))

    def test_binary_boundary(self):
        fg = np.zeros((56,96),bool)
        fg[26:29,16:80] = True
        fg[19:33,43:53] = True
        hollow = fg.copy()
        hollow[21:31,45:51] = False
        np.testing.assert_array_equal(descriptor(fg),descriptor(hollow))
        self.assertIsNone(descriptor(np.zeros_like(fg)))
        with self.assertRaises(ValueError):
            descriptor(fg.astype('u1')*255)
        classifier = Shape()
        # Equal luma despite different paint. Both inputs must give the same prediction.
        g = np.full((56,96,3),190,dtype='u1')
        g[fg] = [0,0,255]
        other = g.copy()
        other[fg] = [76,76,76]
        motion = fg.astype('u1')*100
        a,b = [classifier.predict(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY),motion) for im in (g,other)]
        np.testing.assert_array_equal(a[0],b[0])
        self.assertIsNotNone(a[1])
        np.testing.assert_array_equal(a[1],b[1])

    def test_size_conflict(self):
        self.assertTrue(incompatible(2,36))
        self.assertTrue(incompatible(1,14.65))
        self.assertFalse(incompatible(2,14.65))
        self.assertFalse(incompatible(3,36))
        self.assertFalse(incompatible(4,36))

    def test_no_visual_fallback(self):
        tr = Track(1)
        for i in range(15):
            tr.push(i*.05,Box(self.lens.center,self.lens.center,110,30,
                              np.array([1.,0,0,0,0]),np.zeros(3)))
        obs = describe(tr,self.lens,shape_only=True)
        self.assertIsNone(obs['model'])
        self.assertIsNone(obs['candidate'])
        self.assertIsNone(obs['metric'])
        obs = describe(tr,self.lens,shape_only=True,shape_result=(np.array([0,0,0,.1,.9]),8))
        self.assertEqual(obs['model'],'B739')


if __name__=='__main__':
    unittest.main()
