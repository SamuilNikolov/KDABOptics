import unittest

import numpy as np

from .portable_effects import compare,effects


class PortableEffectsTests(unittest.TestCase):
    def test_preserves_misses_and_secondary(self):
        a = {(0,'DA42'):('correct',.1),(0,'DA62'):('wrong',.3),(1,'DA42'):('miss',np.nan)}
        b = {(0,'DA42'):('abstain',.1),(0,'DA62'):('correct',.3),(1,'DA42'):('miss',np.nan)}
        diff = effects('DA42',a,b)
        self.assertEqual(diff['groups']['target']['cpu']['missed'],1)
        self.assertEqual(diff['groups']['target']['opencv']['abstained'],1)
        self.assertEqual(diff['groups']['secondary']['opencv']['correct'],1)
        self.assertEqual([r['role'] for r in diff['changes']],['target','secondary'])
        with self.assertRaises(ValueError):
            effects('DA42',a,{(0,'DA42'):('correct',.1)})

    def test_rejects_changed_aggregate_or_nonvisual_output(self):
        rows = [dict(observations=[dict(track=1,model=None,visual_model=None,ray_enu=[1,0,0])])]
        expected = dict(same_decoded_pixels=True,changed_frames=1)
        with self.assertRaisesRegex(ValueError,'different backend'):
            compare(rows,rows,expected)
        rows[0]['observations'][0]['model'] = 'C172P'
        with self.assertRaisesRegex(ValueError,'nonvisual'):
            compare(rows,rows,expected)
