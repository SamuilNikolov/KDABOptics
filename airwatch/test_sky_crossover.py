import unittest

from .sky_crossover import balanced_rate,comparable,contrast,plan,pose,score,supported


class WeatherGridTests(unittest.TestCase):
    def test_original_design_preserved(self):
        index=plan()
        self.assertEqual(len(index),55)
        self.assertEqual(sum(c=='original' for a,c in index.values()),29)
        self.assertEqual(index['climb','sunset'],('DA62','new'))

    def test_pose_allows_photometric_change_only(self):
        left='{"cam0":{"ev":1,"fov":7},"cam1":{"ev":3}}'
        self.assertEqual(pose(left),pose(left.replace('"ev":1','"ev":2')))
        self.assertNotEqual(pose(left),pose(left.replace('7','8')))

    def test_metadata_exceptions_are_narrow(self):
        a={'created_utc':'x','replay':{'order_sha256':'old','model':'f'}}
        b={'created_utc':'y','replay':{'order_sha256':'new','model':'f'}}
        self.assertEqual(comparable(a),comparable(b))
        b['replay']['model']='g'
        self.assertNotEqual(comparable(a),comparable(b))

    def sample(self,label='DA62',target='DA62',along=1.,status='supported'):
        return dict(aircraft=target,vote=label,status=status,along_m=along,vertical_m=.1,
                    speed_mps=-2.,start_s=100.,config='one')

    def test_abstentions_and_weighting(self):
        rows=[self.sample(),self.sample(label='DA42'),
              self.sample(label=None,target='C172P',status='missing')]
        radio=[dict(control='unresolved',minus40='behind',plus40='ahead',aircraft='DA62')]
        self.assertEqual(balanced_rate(rows,supported),50.)
        out=score(rows,radio)
        self.assertEqual((out['scheduled'],out['positions'],out['issued'],out['correct']),(3,2,2,1))
        self.assertEqual((out['diamond_swaps'],out['balanced_correct_pct']),(1,25.))

    def test_paired_contrasts(self):
        ok=self.sample()
        missing=self.sample(status='missing',along=777.)
        wrong=self.sample(label='DA42',along=-2.)
        states=[(missing,ok),(ok,wrong),(wrong,missing),(missing,missing)]
        out=contrast(states,[])
        self.assertEqual(out['before_mae_along_m'],1.)
        self.assertEqual(out['after_mae_along_m'],2.)
        self.assertEqual(out['positions_both'],1)
        self.assertEqual(out['correct_gained'],1)
        self.assertEqual(out['correct_lost'],1)
        self.assertIsNone(contrast([(missing,ok)],[])['before_mae_along_m'])
