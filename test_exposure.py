"""Input guards and image-only noise rejection. No game required."""
import unittest
from sequence import exposure,validate_exposures
from detect import Motion
from optics_mcp import tools
import numpy as np

class ExposureTest(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(validate_exposures([0.,1.],1024,[exposure(),exposure(40,7,5000,2,123)]),8)
        for bad in [dict(shutter_ms=1),dict(shutter_ms=-1),dict(shutter_ms=12,samples=4),
                    dict(shutter_ms=10,samples=17),dict(shutter_ms=101,samples=7),
                    dict(shutter_ms=np.nan,samples=9),dict(samples=True),dict(seed=2**31),
                    dict(seed=2.5),dict(electrons=63),dict(read_e=9),dict(electrons=5000,read_e=-1)]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                validate_exposures([10.],1024,[exposure(**bad)])
        for times,rows in [([1.],[]),([0.],[exposure(16,3)]),([1.]*10,[exposure(10,15)]*10)]:
            with self.assertRaises(ValueError):validate_exposures(times,2048,rows)
        schema=next(t['inputSchema'] for t in tools if t['name']=='set_noise')
        self.assertEqual(schema['properties']['seed']['type'],'integer')
        self.assertEqual(len(schema['properties']['id']['enum']),6)
    def test_single_noisy_eye(self):
        rng=np.random.default_rng(814)
        motion=Motion(8,1,adaptive=True)
        for n in range(8):
            frame=np.full((512,768,3),110,np.uint8)
            frame[:256,:256]=rng.normal(110,6,(256,256,1)).astype('B')
            frame[90:98,60+10*n:70+10*n]=180
            frame[350:356,60+10*n:70+10*n]=180
            hits=motion(frame)
        self.assertEqual([k for k,_ in motion.filtered],[0])
        self.assertFalse(motion.overload)
        self.assertEqual({h['camera'] for h in hits if h['area']>50},{0,3})
    def test_cut(self):
        motion=Motion(8,1,adaptive=True)
        frame=np.full((512,768,3),60,np.uint8)
        for _ in range(7):motion(frame)
        frame[256:,512:]=240
        self.assertFalse(motion(frame))
        self.assertEqual(motion.overload,[5])
        self.assertFalse(motion.filtered)
    def test_many_components(self):
        motion=Motion(8,1,adaptive=True)
        frame=np.full((1024,1536,3),60,np.uint8)
        for _ in range(7):motion(frame)
        frame[5:505:46,5:505:46]=240
        self.assertFalse(motion(frame))
        self.assertEqual(motion.overload,[0])
if __name__=='__main__':unittest.main()
