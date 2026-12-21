"""Exercise layout and sensor queue handling without running the game or sending packets."""
import unittest
from types import SimpleNamespace
from mast_layout import layout,verify
from mast_capture import cases,plan,validate,read_json,np
import bridge,ring_control
from buffered_trial import Reader

class Synthetic:
    def __init__(self,events):
        self.events=iter(events)
        self.latest=True
    def read(self,timeout):
        try:stamp,i=next(self.events)
        except StopIteration:raise EOFError
        return SimpleNamespace(serial=i,meta={'seek_stamp':stamp})
    def stats(self):return {}

class TestMount(unittest.TestCase):
    def test_calibration(self):
        for f in [120,130,135,140,145,160,190]:
            cal=read_json(f'Results/Physical/{f}/00.json')['calibration']
            verify(cal,layout(f,1.5,1))
            with self.assertRaises(AssertionError):verify(cal,layout(f,4.5,1))
    def test_bounds(self):
        for f,h in [(30,0),(46,11),(0,1.5),(40,1.5),(260,6),(135,float('nan'))]:
            with self.assertRaises(ValueError):layout(f,h,1)
    def test_spacing(self):
        for key in cases:
            cfg=plan(key)
            obj=cfg['layout']
            _,data,channels=ring_control.packet(obj,bridge.validate)
            self.assertLess(len(data),4096)
            self.assertEqual(len(channels),12)
            q=obj['cameras']
            self.assertEqual(len(q),6)
            for i,c in enumerate(q):
                self.assertAlmostEqual(c['up'],cfg['height_m']-1.5)
                self.assertAlmostEqual(np.hypot(c['forward'],c['right']),.12)
                self.assertAlmostEqual(np.hypot(c['forward']-q[i-1]['forward'],c['right']-q[i-1]['right']),.12)
    def test_repeat(self):
        source=Synthetic([(-1,0)]+[(k,100*k+i) for k in range(1,5) for i in range(53)])
        with Reader(source) as reader:
            self.assertEqual(reader.read(2).serial,0)
            for k in range(1,5):
                self.assertEqual([reader.read(2).serial for _ in range(30)],[100*k+i for i in range(30)])
            self.assertLessEqual(reader.stats()['max_pending'],18)
            with self.assertRaises(EOFError):reader.read(2)
        self.assertFalse(reader.thread.is_alive())
    def test_shutdown(self):
        with Reader(Synthetic([(0,i) for i in range(600)])) as reader:
            self.assertEqual(reader.read(2).serial,0)
        self.assertFalse(reader.thread.is_alive())
if __name__=='__main__':unittest.main()
