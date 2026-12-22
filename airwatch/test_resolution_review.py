"""Check fixed review crops, credit rows, label source and synchronization."""
import unittest

import numpy as np

from .resolution_review import SHOTS,H,W,crop,decision,matched,page


class ResolutionReviewTests(unittest.TestCase):
    def test_credits_cropped_separately(self):
        for edge,credit in ((1280,34),(1920,42)):
            h = edge*9//16
            source = np.zeros((h+credit,edge,3),'u1')
            source[h:] = [80,60,40]
            source[h-1,:] = 255
            view,strip = crop(source,edge,780,348)
            self.assertEqual(view.shape,(288,W,3))
            self.assertFalse(view.any())
            self.assertTrue(np.all(strip==[80,60,40]))
            with self.assertRaises(ValueError):
                crop(source[:h],edge,780,348)

    def test_no_unconfirmed_prediction(self):
        saved = dict(decision='abstained',prediction='',candidate='DA42')
        self.assertEqual(decision(saved)[0],'Type withheld')
        self.assertIn('DA62',decision(dict(saved,decision='wrong',prediction='DA62'))[0])
        self.assertEqual(decision(dict(saved,decision='dropped',status='injected'))[0],'No frame')

    def test_temporal_match_and_blank_outages(self):
        row = dict(status='injected',decision='dropped',frame=138,scene_s=23.)
        sources = [np.full((754,1280,3),255,'u1'),np.full((1122,1920,3),255,'u1')]
        im = page(2,28,sources,[row,row])
        self.assertEqual(im.shape,(H,W,3))
        self.assertTrue(np.all(im[432:466]==255))
        self.assertTrue(np.all(im[810:844]==255))
        self.assertLess(im[160:200].max(),80)
        self.assertLess(im[540:580].max(),80)
        with self.assertRaisesRegex(ValueError,'unpaired'):
            page(2,28,sources,[row,dict(row,scene_s=24.)])
        with self.assertRaisesRegex(ValueError,'unpaired'):
            page(2,27,sources,[row,row])

    def test_incompatible_models(self):
        trials = {shot[:4]:range(540) for shot in SHOTS}
        runs = [(dict(edge=w,hashes={'head':'same'}),trials) for w in (1280,1920)]
        matched(runs)
        for key in ('hashes','backend','threads','bridge_gaps','sustain'):
            with self.assertRaisesRegex(ValueError,'inconsistent model'):
                matched([runs[0],(dict(runs[1][0],**{key:'different'}),trials)])
        with self.assertRaisesRegex(ValueError,'incomplete shot'):
            matched([runs[0],(runs[1][0],{})])
