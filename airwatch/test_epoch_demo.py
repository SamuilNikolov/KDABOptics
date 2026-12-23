import unittest
from .epoch_demo import load,events,summary
from .epoch_bias import reader


class DemoTests(unittest.TestCase):
    def test_bias_and_timing_are_independent_questions(self):
        for clip,size in [('airbus',27.10),('diamond',25.69)]:
            item = load(clip)
            step = summary(clip,item,'shift')
            self.assertEqual(step['conditional_estimate_m'],size)
            self.assertTrue(step['image_support'])
            hidden = summary(clip,item,'hidden')
            self.assertTrue(hidden['image_support'])
            self.assertEqual(hidden['finding'],'clock_ambiguous')
            for case in ('clean','cancellation'):
                self.assertIsNone(summary(clip,item,case)['conditional_estimate_m'])
            self.assertEqual(summary(clip,item,'combined')['finding'],'beyond_clock_budget')

    def test_metadata_and_causal_prefix(self):
        item = load('diamond')
        inputs = events(item,'hidden')
        s = reader('DEMO')
        total = list(s.run(inputs))
        for e in inputs:
            if 'data' in e:
                self.assertNotIn('imposed_m',e['data'])
        other = reader('DEMO')
        n = len(inputs)//2
        first = list(other.run(inputs[:n]))
        self.assertEqual(first,total[:len(first)])
        self.assertEqual(first+list(other.run(inputs[n:])),total)
