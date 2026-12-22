"""Ensure variable-rate phone recordings keep their own clock in replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import cv2

from .run import exposure_times, external


SPEC = Path(__file__).with_name('micaplex_8deg.json')


class ExposureTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.csv = Path(directory.name)/'times.csv'
        self.csv.write_text('frame,exposure_s\n0,100.01\n1,100.04\n2,100.15\n',encoding='utf-8-sig')

    def test_variable_rate(self):
        for fps in (0,30):
            with patch.object(cv2,'VideoCapture') as cap:
                video = cap.return_value
                video.get.return_value = fps
                video.read.side_effect = [(True,None)]*3+[(False,None)]
                frames = list(external('file.mov',SPEC,0,self.csv))
                self.assertEqual([f[1] for f in frames],[100.01,100.04,100.15])
                self.assertTrue(all(f[1]==f[2] for f in frames))
                video.release.assert_called_once()

    def test_count_mismatch(self):
        for n in (0,2,4):
            with patch.object(cv2,'VideoCapture') as cap:
                video = cap.return_value
                video.read.side_effect = [(True,None)]*n+[(False,None)]
                with self.assertRaisesRegex(ValueError,'exposure'):
                    list(external('file.mov',SPEC,0,self.csv))
                video.release.assert_called_once()

    def test_bad_clock(self):
        for bad in ('','0,NaN','0,inf','1,1','0,1\n1,1','0,1\n1,0','0,1\n2,2','0,1,bad'):
            self.csv.write_text('frame,exposure_s\n'+bad,encoding='utf8')
            with self.assertRaises(ValueError):
                exposure_times(self.csv)
        self.csv.write_text('frame,arrival_s\n0,1',encoding='utf8')
        with self.assertRaises(ValueError):
            exposure_times(self.csv)

    def test_exclusive(self):
        with patch.object(cv2,'VideoCapture') as cap:
            for source,start in [('0',0),('file.mov',123)]:
                with self.assertRaises(ValueError):
                    list(external(source,SPEC,start,self.csv))
            cap.assert_not_called()
