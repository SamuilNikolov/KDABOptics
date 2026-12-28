import unittest

from .directional_error import components,summarize,training_offset


class DirectionTests(unittest.TestCase):
    def test_published(self):
        from .check_directional import check
        self.assertEqual(check(),176)

    def test_error_accounting_and_signs(self):
        r=dict(optical_forward_mps=50.,age_true_s=.2,exposure_minus_snapshot_s=.1,
               frame_reading_s=.11,age_reading_s=.18,report_minus_image_m=-12.,
               along_error_m=-1.,along_speed_error_mps=2.,noise_e_m=-2.,noise_n_m=40.,noise_u_m=0.)
        x=components(r,(1.,0.,0.))
        for a,b in zip(x,(2.5,3.5,1.,.6,-2.,-.5,3.4),strict=True):
            self.assertAlmostEqual(a,b)
        self.assertAlmostEqual(sum(x[2:]),x[0])
        r['age_reading_s']=1.
        with self.assertRaises(ValueError):
            components(r,(1.,0.,0.))

    def test_recompute_endpoints_per_packet(self):
        rows=[(2.,1.,1.,1.,0.,0.,0.),(8.,5.,2.,0.,0.,6.,0.),(4.,1.,3.,1.,0.,0.,0.)]
        self.assertEqual(summarize(rows,'paired'),(3.,5.))
        self.assertEqual(summarize(rows,'omit_position'),(0.,2.))
        self.assertEqual(summarize(rows,'perfect_time'),(2.,2.))
        with self.assertRaises(ValueError):
            summarize(rows[:2],'paired')

    def test_calibrate_never_uses_same_aircraft_or_draw_half(self):
        rows=[('a','1',0,1,129,2.),('a','2',0,2,239,4.),
              ('a','3',0,3,129,100.),('a','1',0,1,3,-10.),('b','4',0,5,130,0.)]
        self.assertEqual(training_offset(rows,'a','3',0),(3.,2,2,2,2))
        with self.assertRaises(ValueError):
            training_offset(rows,'a','3',1)

    def test_calibration_balances_repeats(self):
        rows=[('p','a',0,1,x,1.) for x in range(128)]
        rows.extend([('p','b',0,2,1,6.),('p','b',1,3,1,10.)])
        self.assertEqual(training_offset(rows,'p','held',1),(4.5,2,3,3,130))
