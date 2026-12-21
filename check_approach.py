"""In-memory integrity checks for the faint-motion research path."""
from check_stream import test_frame
from optics import lens_from_record
from corroborate import pairs
from gray_sequence import Writer,read
from proposals import ImageTracker
from live_vision import Vision
from types import SimpleNamespace
from pathlib import Path
import unittest,cv2,numpy as np,tempfile,struct

class TestMotion(unittest.TestCase):
    def images(self):
        for i in range(17):
            frame=test_frame(i)
            for c in [0,1]:
                x=87+i*3+256*c
                frame.bgr[127:130,x:x+3]=[8,4,7]
            yield frame

    def test_crc_and_color(self):
        a=ImageTracker(None,adaptive=True)
        b=ImageTracker(None,adaptive=True)
        a.propose.detector.threshold=b.propose.detector.threshold=2
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'raw.gray'
            with Writer(path,256) as writer:
                for f in self.images():writer.append(cv2.cvtColor(f.bgr,cv2.COLOR_BGR2GRAY))
            observed=0
            for f,gray in zip(self.images(),read(path),strict=True):
                self.assertFalse(gray.flags.writeable)
                before=a.step(f.bgr)
                self.assertEqual(before,b.step(gray))
                observed+=len(before)
            self.assertEqual(observed,20)
            data=path.read_bytes()
            for corrupt in (data+b'x',data[:-2],data[:20]+bytes(x^1 for x in data[20:24])+data[24:],
                            data[:8]+struct.pack('<I',8192)+data[12:]):
                path.write_bytes(corrupt)
                with self.assertRaises(ValueError):list(read(path))

    def test_assignment(self):
        cams=[lens_from_record(test_frame().meta,j) for j in range(6)]
        def obs(cam,x=127.5,hits=2):
            return dict(camera=cam,hits=hits,center=[x,127.5],bbox=[127,127,130,130])
        self.assertEqual(pairs([obs(0),obs(1),obs(1,127.6)],cams),[{1},{0},set()])
        self.assertEqual(pairs([obs(0),obs(1,151),obs(2,hits=1)],cams),[set()]*3)
        self.assertEqual(pairs([obs(0,-20),obs(1,-20)],cams),[set(),set()])
        cams[0].eye=np.array([.02,0,0])
        self.assertEqual(pairs([obs(0),obs(1)],cams),[set(),set()])

    def test_live_reset(self):
        hub=SimpleNamespace(align_reports=lambda t,s:{})
        reject=lambda p:[.01]*len(p)
        v=Vision(hub,['C172P'],model=reject,paired_motion=True)
        with self.assertRaises(ValueError):Vision(hub,[],model=reject,paired_motion=True,history_stride=3)
        for i,f in enumerate(self.images()):
            row=v.publish(f,{})
            self.assertEqual(row['detector'],'paired_motion')
            self.assertEqual(len(row['objects']),0 if i<8 else 2)
            for o in row['objects']:
                self.assertEqual(o['route'],'paired_motion')
                self.assertEqual(o['support'],[1-o['camera']])
        f=test_frame(17)
        f.meta['weather']={'haze':1}
        row=v.publish(f,{})
        self.assertEqual(row['phase'],'warming')
        self.assertEqual(row['epoch'],2)
        v.state.reset('explicit reset')
        self.assertEqual(v.publish(f,{})['epoch'],3)
        self.assertEqual(v.state.tracker.i,1)

    def test_before_after_filter(self):
        from corroborate import Corroborated
        from guarded_motion import GuardedMotion,retained
        calibration=[lens_from_record(test_frame().meta,j) for j in range(6)]
        # Score all patches positive so unmatched weak pixels can be tested.
        count=[0,0]
        def classifier(slot):
            def run(x):
                count[slot]+=len(x)
                return [.85]*len(x)
            return run
        a=Corroborated(classifier(0),calibration)
        b=GuardedMotion(classifier(1),calibration)
        for n,f in enumerate(self.images()):
            f.bgr[130,610+3*n]=3
            f.bgr[390,100+3*n]=3
            f.bgr[390,356+3*n]=3
            old=[q for q in a.step(f.bgr) if retained(q)]
            self.assertEqual(b.step(f.bgr),old)
            self.assertEqual(a.i,b.i)
            if n>8:
                self.assertTrue(any(q['peak']==3 and q['support'] for q in old))
                self.assertFalse(any(q['camera']==2 for q in old))
        self.assertLess(count[1],count[0])

if __name__=='__main__':unittest.main()
