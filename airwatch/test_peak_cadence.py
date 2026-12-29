import unittest

from .peak_cadence import dispatch


class DispatchTests(unittest.TestCase):
    def test_latest_and_drop(self):
        t=[0.,40.,80.,120.,160.]
        c=[95.,10.,10.,40.,50.]
        self.assertEqual(dispatch(t,c,'latest'),[(0.,95.),None,(95.,105.),(120.,160.),(160.,210.)])
        self.assertEqual(dispatch(t,c,'drop_busy'),[(0.,95.),None,None,(120.,160.),(160.,210.)])
        self.assertEqual(dispatch(t,c,'fifo')[1:3],[(95.,105.),(105.,115.)])

    def test_latest_does_not_wait_for_future(self):
        self.assertEqual(dispatch([1.,2.,4.],[1.,4.,6.],'latest'),[(1.,2.),(2.,6.),(6.,12.)])
        for t,c in (([1.],[0.,2.]),([1.,1.],[3.,4.]),([1.],[-1.])):
            with self.assertRaises(ValueError):
                dispatch(t,c,'fifo')


if __name__=='__main__':
    unittest.main()
