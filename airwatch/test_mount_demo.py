from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import mount_demo as demo


class MountDemoTests(TestCase):
    def test_states_are_distinct_and_include_the_observed_type(self):
        self.assertEqual(demo.result('miss',None)[0],'No detection')
        self.assertEqual(demo.result('abstain',None)[0],'Type withheld')
        self.assertIn('DA42',demo.result('wrong','DA42')[0])
        self.assertNotEqual(demo.result('wrong','DA42')[1],demo.result('correct','DA42')[1])
        with self.assertRaises(ValueError):
            demo.result('unknown',None)

    def test_shots_within_recorded_sensor_and_clock(self):
        self.assertEqual(demo.COUNT*len(demo.SHOTS),450)
        for clip,start,x,y in demo.SHOTS:
            self.assertTrue(0<=start<=540-demo.COUNT)
            self.assertTrue(0<=x<=1280-demo.W)
            self.assertTrue(0<=y<=720-demo.H)
            self.assertEqual(len(clip.split('_')),3)

    def test_both_panels_share_the_same_source_crop(self):
        sensor = np.zeros((752,1312,3),np.uint8)
        sensor[:,:,0] = np.arange(1312,dtype=np.uint8)
        row = dict(item=None,shift=(0.,0.),state='miss',motion=0.)
        views = {m:[row] for m in demo.VIEWS}
        with patch.object(demo,'text'):
            image = np.asarray(demo.render(0,0,sensor,views,'test'))
        self.assertEqual(image.shape,(720,1280,3))
        left = image[162:162+demo.H,20:20+demo.W]
        right = image[162:162+demo.H,650:650+demo.W]
        np.testing.assert_array_equal(left,right)
        _,_,x,y = demo.SHOTS[0]
        np.testing.assert_array_equal(left[:,:,2],sensor[y+16:y+16+demo.H,x+16:x+16+demo.W,0])

    def test_no_incomplete_input_or_overwrite(self):
        with TemporaryDirectory() as tmp,patch.object(demo.subprocess,'Popen') as launch:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                demo.encode(folder,folder/'output')
            (folder/'audit').mkdir()
            (folder/'audit/receipt.json').touch()
            with self.assertRaises(ValueError):
                demo.encode(folder,folder/'audit')
            launch.assert_not_called()
