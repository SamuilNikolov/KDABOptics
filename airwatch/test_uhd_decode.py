"""Small timing and pixel-identity regressions for the saved-video decoder."""
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import unittest

import cv2
import numpy as np

from .recordings import Recording
from .run import main
from .uhd_decode import summary,verify


class DecoderTests(unittest.TestCase):
    def test_pool_and_cleanup(self):
        rec = Recording.__new__(Recording)
        rec.path,rec.serials = Path('clip'),[10,11]
        for options,k in [({},None),({'single_decoder':True},1),({'decoder_threads':2},2),({'decoder_threads':4},4)]:
            with patch.object(cv2,'VideoCapture') as factory:
                buf = factory.return_value
                buf.retrieve.return_value = True,None
                self.assertEqual(list(rec.frames(**options)),[(0,None),(1,None)])
                if k is None:
                    factory.assert_called_once_with(str(rec.path/'Live.mp4'))
                else:
                    factory.assert_called_once_with(str(rec.path/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,k])
                buf.release.assert_called_once()

    def test_invalid_pool(self):
        for k in (0,5,True,2.5):
            with self.assertRaises(ValueError):
                list(Recording.frames(None,decoder_threads=k))
        with self.assertRaises(ValueError):
            list(Recording.frames(None,decoder_threads=1,single_decoder=True))
        with patch('sys.argv',['airwatch.run','--source','0','--decoder-threads','2']),patch('sys.stderr'),self.assertRaises(SystemExit):
            main()

    def test_timing(self):
        series = [100.]+[10.]*539
        stats = summary(series,5.5)
        self.assertEqual((stats['first_ms'],stats['over_budget'],stats['ms95']),(100.,1,10.))
        for bad,t in [(series,5.),(series[:-1],6.),([np.nan]*540,6.)]:
            with self.assertRaises(ValueError):
                summary(bad,t)

    def test_native_pixels_must_match(self):
        frame = np.zeros((6,9,3),'u1')
        expected = sha256(np.zeros((2,3,3),'u1')).hexdigest()
        with patch('airwatch.uhd_decode.images',return_value=[frame]):
            self.assertEqual(verify(None,expected),sha256(frame).hexdigest())
            with self.assertRaisesRegex(ValueError,'normalized'):
                verify(None,'invalid')
        # An off-center pixel is invisible to the reduced sweep, visible to native crops.
        changed = frame.copy()
        changed[0,0,0] = 1
        with patch('airwatch.uhd_decode.images',side_effect=[[frame],[changed]]):
            with self.assertRaisesRegex(ValueError,'native pixels'):
                verify(None,expected)
