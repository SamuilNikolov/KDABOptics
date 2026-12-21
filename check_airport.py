"""Geometry, optical session state and bounded sensor behavior. No engine or network."""
import io,unittest,contextlib
from unittest.mock import patch
import cv2
from airport_layout import design,check_opposites,names,validate,axes,np,read_json
from airport_trial import transfer,plan
from mast_layout import verify
from adaptive_motion import SparseMotion,AdaptiveGuard
from camera_isolation import Isolation
from detect import Motion
import ring_control,bridge,lab,scope

class Airport(unittest.TestCase):
    def test_specs(self):
        for name in names:
            packet=design(name,6.)
            msg,data,channels=ring_control.packet(packet,bridge.validate)
            self.assertEqual(len(channels),12)
            self.assertLess(len(data),4096)
            self.assertEqual([q['up'] for q in msg['cameras']],[4.5]*6)
        for name in ('opposed','split'):
            p=design(name)
            self.assertEqual(check_opposites(p),5.)
            # Check the two complementary pairs independently of the two narrow views.
            az=np.radians(np.arange(360))[None,:]
            el=np.radians(np.arange(-90,91))[:,None]
            xyz=np.stack(np.broadcast_arrays(np.cos(el)*np.sin(az),np.cos(el)*np.cos(az),np.sin(el)),axis=-1)
            margin=[]
            for row in p['cameras'][1:5]:
                unit=axes(row['heading'],row['pitch'])[0]
                margin.append(row['fov']*.5-np.degrees(np.arccos(np.clip(xyz@unit,-1,1))))
            self.assertGreaterEqual(np.min(np.sort(margin,axis=0)[-2]),4.99999)
    def test_schedule(self):
        t=transfer()
        self.assertEqual(len(t),30)
        for name in names:self.assertEqual(t,plan('transfer_'+name)['windows'])
    def test_captures(self):
        for key,name,h in [('pair','approach',1.5),('raised','ring',6)]:
            cal=read_json(f'Results/Mast/{key}/00.json')['calibration']
            validate(cal,name,h)
    def test_control(self):
        for i,name in enumerate(names):
            h=4.5
            packet=design(name,h)
            c={f'cam{j}':dict(fov=x['fov'],forward=axes(x['heading'],x['pitch'])[0].tolist()) for j,x in enumerate(packet['cameras'])}
            with patch('airport_layout.apply',return_value=dict(frame=111)) as fake:
                scope.cycle_layout(dict(cameras=c),h)
                fake.assert_called_once_with(names[(i+1)%len(names)],h)
    def test_command(self):
        for n in names:
            q=lab.parse_options(['--monitor','--rooftop','--roof-layout',n,'--mast-height','6','--sensor-noise','8000'])
            self.assertTrue(q.direct and q.cache_direct and q.paired_motion)
            self.assertEqual(q.mast_height,6.)
            self.assertIsNone(q.fisheye_fov)
            self.assertIn('--airport',lab.viewer_args(q))
        self.assertTrue(lab.parse_options(['--adaptive-noise']).paired_motion)
        for args in [['--mast-height','6'],['--roof-layout','ring'],['--sensor-noise','4'],
                     ['--rooftop','--roof-layout','split','--fisheye-fov','135'],
                     ['--rooftop','--roof-layout','split','--ring-radius','0.1'],
                     ['--rooftop','--roof-layout','split','--planar'],['--rooftop','--mast-height','nan'],
                     ['--adaptive-noise','--history-stride','2']]:
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                lab.parse_options(args)
    def test_clean(self):
        current=SparseMotion()
        ref=Motion(threshold=2,min_area=1,adaptive=True)
        ref.kernel=current.kernel
        for j in range(14):
            im=np.full((512,768),110,np.uint8)
            for cam in range(6):cv2.circle(im,(cam%3*256+20+j*7,cam//3*256+90),4,70,-1)
            self.assertEqual(current(im),ref(im))
        self.assertFalse(current.overload)
    def test_noise(self):
        tracker=AdaptiveGuard(lambda _: [],[None]*6,True)
        state=Isolation()
        state.install(tracker,True)
        motion=tracker.propose.detector.original
        rng=np.random.default_rng(110)
        for j in range(16):
            a=np.clip(rng.normal(126,4,(512,768)),0,255).astype('uint8')
            if j<7:self.assertFalse(motion(a))
            else:
                hits=motion(a)
                self.assertLessEqual(len(hits),96*6)
                self.assertTrue(motion.filtered)
                self.assertFalse(motion.overload)
        state.warming={0,4}
        self.assertFalse(any(q['camera'] in state.warming for q in motion(a)))
if __name__=='__main__':unittest.main()
