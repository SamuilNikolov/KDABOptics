import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from .template_challenge import projected,sensor,audit_state,decisions,projection
from .test_reference_transfer import camera,horizon
from .survey_trials import survey,fingerprint


class TemplateTest(unittest.TestCase):
    def setUp(self):
        self.lens=camera()
        self.moved=sensor(self.lens)
        self.h=projection(self.moved)@np.linalg.inv(projection(self.lens))
        self.row=dict(track=7,center_px=[625.,330.],anchor_px=[625.,351.],width_px=80.)

    def test_projection(self):
        camera0=self.lens
        previous=fingerprint(camera0)
        result=projected([self.row],self.h,[1280,720])[0]
        for key in ('center_px','anchor_px'):
            ray=camera0.rays([self.row[key]])[0]
            expected=self.moved.project(camera0.eye+1300.*ray)[0][0]
            np.testing.assert_allclose(result[key],expected,atol=.0001)
        self.assertEqual(result['track'],7)
        self.assertIs(result['original'],self.row)
        self.assertEqual(previous,fingerprint(camera0))
        self.assertLess(result['width_px'],80.)

    def test_reject_outside(self):
        large=np.array([[1.,0.,-3000.],[0.,1.,0.],[0.,0.,1.]])
        self.assertFalse(projected([self.row],large,[1280,720]))
        self.assertFalse(projected([],self.h,[1280,720]))

    def test_support_uses_detector_grid(self):
        moved=projected([self.row],self.h,[1280,720])[0]
        track=SimpleNamespace(matches=[(219,{},self.row),(303,{},moved)])
        group=SimpleNamespace(lenses=(1,2),tracks={1:track})
        with patch('airwatch.template_challenge.selected') as stub:
            audit_state(group,{},(1,3),None,0.,'test')
            source=stub.call_args.args[0]
        self.assertEqual(source.lenses,(1,3))
        self.assertEqual(group.lenses,(1,2))
        self.assertIs(source.tracks[1].matches[1][2],self.row)
        self.assertIs(group.tracks[1].matches[1][2],moved)

    def test_movement_and_label_bias(self):
        source=horizon()
        image=cv2.warpPerspective(source,self.h,(1280,720))
        for shift in (0.,5.):
            fit,check=survey(self.moved,583,shift,shift)
            result=decisions(self.lens,source,image,fit,check)
            self.assertIsNotNone(result['background'])
            self.assertEqual(result['confirmed'] is None,shift>0.)
            self.assertIs(result['unchanged'],self.lens)
