import unittest
from unittest.mock import patch
import cv2
import numpy as np

import bridge
from optics import axes,lens_from_record
from tower import Director,passes,HEADER
from .tower import PairedFrames,Recognition,compose,project


def sensor(fov=8.,az=250.):
    basis = axes(az)
    return dict(fov=fov,projection=1,fit=1,height=720,cx=639.5,cy=639.5,
                k=[0.]*4,f_px=640/np.tan(np.radians(fov/2)),enu=[15.,10.,4.],
                forward=basis[0].tolist(),right=basis[1].tolist(),up=basis[2].tolist())


def metadata():
    return dict(edge=1280,time_s=1.,settled=True,seek_stamp=4.,
                cameras={'cam0':sensor(),'cam1':sensor(24.)})


class SilentHub:
    def __init__(self):
        self.cache = {}

    def push(self,kind,key,data):
        if kind=='poses':
            bridge.validate_poses(data)
        else:
            bridge.validate(kind,key,data)
        self.cache[kind,key] = data


class TowerTests(unittest.TestCase):
    def test_no_stale_overlays(self):
        class Recognizer:
            center = [0,0]
            def step(self,meta,image):
                self.cost = meta['time_s']
                self.center[0] = image[0]
                return [dict(center_px=self.center,width_px=5,height_px=3,model='C172P',track=3)]

            def reset(self):
                self.center[0] = -1

        for threaded in (True,False):
            viewer = PairedFrames(Recognizer(),threaded)
            try:
                first = viewer.push(metadata(),[1],[11])
                second = viewer.push(dict(metadata(),time_s=2.),[2],[22])
                if threaded:
                    self.assertIsNone(first)
                    first = second
                    self.assertIsNone(viewer.push(dict(metadata(),seek_stamp=9.),[3],[33]))
                viewer.reset()
                m,primary,wide,rows,cost = first
                self.assertEqual((m['time_s'],primary,wide,rows[0]['center_px'],cost),
                                 (1.,[1],[11],(1,0),1.))
                self.assertIsNone(viewer.drain())
            finally:
                viewer.close()

    def test_program(self):
        shots = passes()
        self.assertEqual(len(shots),10)
        for shot in shots:
            self.assertNotIn('actor',shot)
            self.assertLessEqual(shot['field'],22.)
            self.assertGreater(shot['start'],0.)
        self.assertEqual([s['phase'] for s in shots],['departure','landing']*5)

    def test_registered_directions(self):
        m = metadata()
        detail,wide = (lens_from_record(m,j,True) for j in (0,1))
        a,ok = project(detail,wide,[[639.5,359.5],[740.,315.]])
        self.assertTrue(ok.all())
        self.assertTrue(np.allclose(a[0],wide.center))
        self.assertAlmostEqual((a[1,0]-639.5)/100.5,wide.f/detail.f,places=6)
        wide.eye = wide.eye+[1.,0.,0.]
        with self.assertRaises(ValueError):
            project(detail,wide,[600.,400.])

    def test_only_moving_context_does_not_reset(self):
        m = metadata()
        with patch('airwatch.tower.Network'),patch('airwatch.tower.Analyzer') as factory:
            recognizer = Recognition('bundled')
            image = np.zeros((720,1280,3),np.uint8)
            recognizer.step(m,image)
            m['cameras']['cam1'] = sensor(65.,90.)
            m['time_s'] += .03
            recognizer.step(m,image)
            recognizer.step(m,image)
            self.assertEqual(recognizer.epochs,1)
            self.assertEqual(factory.return_value.step.call_count,2)
            m['cameras']['cam0'] = sensor(9.,210.)
            recognizer.step(m,image)
            recognizer.step(dict(m,seek_stamp=8.),image)
            self.assertEqual(recognizer.epochs,3)
            self.assertFalse(recognizer.step(dict(m,settled=False),image))
            with self.assertRaises(ValueError):
                recognizer.step(dict(m,aircraft={}),image)

    def test_unreleased_type_never_drawn(self):
        m = metadata()
        a,b = (lens_from_record(m,j,True) for j in (0,1))
        img = np.zeros((720,1280,3),np.uint8)
        row = dict(center_px=[600.,300.],width_px=110.,height_px=60.,track=2,model=None)
        first = compose(img,img,a,b,[dict(row,candidate='A320neo')])
        other = compose(img,img,a,b,[dict(row,candidate='DA62')])
        self.assertTrue(np.array_equal(first,other))
        self.assertTrue(first.any())
        self.assertFalse(img.any())
        self.assertFalse(compose(img,img,a,b,[row],labels=False).any())

    def test_director_pan_and_retarget(self):
        with patch.dict(bridge.limits,{'fov':(4.,240.)}):
            hub = SilentHub()
            d = Director(hub,'clear')
            d.select(0)
            m = dict(metadata(),seek_stamp=d.seek,weather=dict(t=d.weather_stamp))
            self.assertFalse(d.resume_if_ready(m))
            m['seek_stamp'] = d.seek
            self.assertTrue(d.resume_if_ready(m))
            d.view = lens_from_record(m,1,True)
            d.mouse(cv2.EVENT_LBUTTONDOWN,200,300,0,None)
            d.mouse(cv2.EVENT_MOUSEMOVE,430,340,cv2.EVENT_FLAG_LBUTTON,None)
            d.mouse(cv2.EVENT_MOUSEWHEEL,400,300,120<<16,None)
            d.flush()
            self.assertFalse(d.auto)
            self.assertLess(d.fov,24.)
            self.assertEqual(hub.cache['poses','scene']['items'][0]['id'],'cam1')
            d.mouse(cv2.EVENT_RBUTTONDOWN,640,360+HEADER,0,None)
            detail = hub.cache['poses','scene']['items'][0]
            self.assertEqual(detail['id'],'cam0')
            self.assertAlmostEqual(detail['heading'],250.-d.rig['heading_deg'],places=1)
            d.key(32,m)
            self.assertEqual(d.rate,0.)
            self.assertFalse(d.key(27,m))
