"""Verify monitor presets and raster isolation without taking over the desktop."""
import unittest,contextlib,io,copy
import numpy as np
import lab,scope

class Monitor(unittest.TestCase):
    def test_profiles(self):
        base=lab.parse_options([])
        self.assertTrue(not base.layered and not base.scenic and not base.rooftop)
        self.assertIsNone(base.fisheye_fov)
        self.assertEqual(base.start,8.25)
        self.assertEqual(lab.viewer_args(base),[])
        trial=lab.parse_options(['--demo','--rooftop','--monitor'])
        self.assertTrue(trial.paced and trial.layered and trial.multi_cube and trial.paired_motion)
        self.assertEqual(trial.fisheye_fov,(135,)*6)
        self.assertEqual(trial.fisheye_pitch,25)
        self.assertEqual(lab.viewer_args(trial)[2:],['--control','--radius','0.12'])
        custom=lab.parse_options(['--fisheye-fov','120,125,130,135,140,145','--rooftop',
                                  '--ring-radius','0','--fisheye-pitch','12','--grid','1','--save-monitor','--start','0'])
        self.assertEqual(custom.fisheye_fov[4],140)
        self.assertEqual((custom.ring_radius,custom.fisheye_pitch,custom.grid,custom.start),(0,12,1,0))
        self.assertEqual(lab.viewer_args(custom)[2:],['--save'])
        for args in [['--approach-pair'],['--runway-pair'],['--monitor','--save-monitor'],
                     ['--ring-radius','0.35'],['--grid','0'],['--history-stride','2']]:
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                lab.parse_options(['--rooftop']+args)
    def test_isolation(self):
        h,p=scope.archive('PacedPlanes')
        before=p.copy()
        info=copy.deepcopy(h)
        p.flags.writeable=False
        for k in range(-1,6):
            im=scope.draw(h,p,k)
            self.assertEqual(im.size,(1600,914))
        self.assertTrue(np.array_equal(before,p))
        self.assertEqual(h,info)
        h['vision'].update(phase='settling',tracks={},objects=[])
        h['vision'].pop('withheld_lenses',None)
        scope.draw(h,p)
        h['vision']['frame']+=1
        with self.assertRaises(AssertionError):scope.draw(h,p)
    def test_crop(self):
        a=np.zeros((256,256,3),np.uint8)
        for x,y in ((0,0),(0,255),(255,0),(255,255),(100.2,155.9)):
            a[round(y),round(x)]=[1,2,3]
            p=scope.clip(a,(x,y),84,31)
            self.assertEqual(p.shape,(31,84,3))
            self.assertEqual(p[15,42].tolist(),[1,2,3])
if __name__=='__main__':unittest.main()
