import unittest
from unittest.mock import patch
import cv2
import numpy as np

import bridge
from tower import Director
import tower_weather as sky
from .test_tower import SilentHub,metadata


class TowerWeatherTest(unittest.TestCase):
    def test_full_settings(self):
        for name in sky.SKIES:
            data = sky.recipe(name)
            weather,clouds,rain,lens,*_ = sky.packets(data)
            self.assertEqual(clouds[2]['layers'],data['layers'])
            self.assertEqual(weather[2]['sun_kelvin'],data['sun_kelvin'])
            self.assertTrue(0<=lens[2]['ev']<=24)
            if name=='sunset':
                self.assertTrue(0<weather[2]['sun_elevation']<4)
                self.assertTrue(249<weather[2]['sun_azimuth']<257)
            if name=='cold-front':
                self.assertGreater(rain[2]['rain'],0)
            data['layers'][0]['coverage'] = -1
            self.assertNotEqual(sky.recipe(name),data)
            with self.assertRaises(ValueError):
                sky.packets(data)

    def test_invalid_decks(self):
        for layers in ([],[sky.LOW]*4,[sky.LOW,sky.LOW],[sky.HIGH,sky.LOW],
                       [dict(sky.LOW,scale_m=0)],[dict(sky.LOW,coverage=True)],
                       [dict(sky.LOW,billow=float('nan'))],[dict(sky.LOW,wind=123)]):
            with self.assertRaises(ValueError):
                bridge.validate('clouds','site',dict(t=1.,layers=layers))
        with self.assertRaises(ValueError):
            bridge.validate('clouds','site',dict(t=1.,layers=[sky.LOW],coverage=.4))

    def test_wind_pair_and_inheritance(self):
        p = sky.Panel(sky.recipe('three-decks'))
        p.key(ord('t'))
        p.key(ord('2'))
        p.mouse(cv2.EVENT_LBUTTONDOWN,359,585,0)
        layer = p.data['layers'][1]
        self.assertEqual(layer['wind_east_mps'],60)
        self.assertEqual(layer['wind_north_mps'],p.data['north_mps'])
        p.key(ord('1'))
        p.mouse(cv2.EVENT_MOUSEMOVE,171,585,cv2.EVENT_FLAG_LBUTTON)
        self.assertNotIn('wind_east_mps',p.data['layers'][0])
        p.key(ord('2'))
        sky.packets(p.data)
        p.data['layers'][1]['wind_east_mps'] = -1
        weather,clouds,rain,*_ = sky.packets(p.data)
        meta = dict(weather=dict(weather[2],t=1,clouds=dict(clouds[2],t=2)),
                    precipitation=dict(rain[2],t=3))
        self.assertTrue(sky.acknowledged(p.data,meta,(1,2,3)))
        from copy import deepcopy
        invalid = deepcopy(meta)
        del invalid['weather']['clouds']['layers'][1]['wind_east_mps']
        self.assertFalse(sky.acknowledged(p.data,invalid,(1,2,3)))
        p.key(ord('u'))
        self.assertNotIn('wind_east_mps',layer)
        self.assertNotIn('wind_north_mps',layer)
        sky.packets(p.data)
        for bad in [dict(wind_north_mps=1),dict(wind_east_mps=-61,wind_north_mps=0),
                    dict(wind_east_mps=0,wind_north_mps=float('nan'))]:
            with self.assertRaises(ValueError):
                bridge.validate_decks([dict(layer,**bad)])

    def test_gain_lut(self):
        original = np.tile(np.arange(256,dtype='uint8')[None,:,None],(2,1,3))
        copy = original.copy()
        for name in ('low-only','sunset'):
            lut = sky.response(sky.recipe(name))
            out = sky.apply_response(original,lut)
            if name=='low-only':
                self.assertIs(out,original)
            else:
                self.assertTrue(np.array_equal(out[:,:,1],original[:,:,1]))
                self.assertTrue(np.all(out[:,:,2]>=original[:,:,2]))
                self.assertTrue(np.all(out[:,:,0]<=original[:,:,0]))
                self.assertTrue(np.array_equal(original,copy))

    def test_edit_limits(self):
        editor = sky.Panel(sky.recipe('three-decks'))
        for i in '123':
            editor.key(ord(i))
            for y,_,_ in list(editor.rows()):
                editor.mouse(cv2.EVENT_LBUTTONDOWN,244,y,0)
                for x in (0,500,215):
                    editor.mouse(cv2.EVENT_MOUSEMOVE,x,y,cv2.EVENT_FLAG_LBUTTON)
                    sky.packets(editor.data)
                editor.mouse(cv2.EVENT_LBUTTONUP,0,y,0)
        editor.key(ord('-'))
        self.assertEqual(len(editor.data['layers']),2)
        img = np.zeros((803,1280,3),'u1')
        editor.draw(img)
        self.assertTrue(img[:,:470].any())
        self.assertFalse(img[:,470:].any())

    def test_change_precipitation(self):
        p = sky.Panel(sky.recipe('low-only'))
        p.key(ord('t'))
        for y,_,_ in list(p.rows())[6:]:
            p.mouse(cv2.EVENT_LBUTTONDOWN,359,y,0)
            p.mouse(cv2.EVENT_LBUTTONUP,359,y,0)
        self.assertEqual(sky.packets(p.data)[2][2],dict(rain=1,snow=1,east_mps=30,north_mps=30))
        p.mouse(cv2.EVENT_LBUTTONDOWN,200,425,0)
        self.assertFalse(p.precip)
        p.data['rain'] = 2
        with self.assertRaises(ValueError):
            sky.packets(p.data)

    def test_switch_and_reset(self):
        p = sky.Panel(sky.recipe('three-decks'))
        p.key(ord('p'))
        self.assertEqual(p.data,sky.recipe('sea-breeze'))
        p.key(ord('+'))
        self.assertEqual(len(p.data['layers']),3)
        p.key(ord('3'))
        p.key(ord('-'))
        p.key(ord('+'))
        self.assertEqual(p.focus,2)
        sky.packets(p.data)

    def test_select_and_revert(self):
        with patch.dict(bridge.limits,{'fov':(4.,240.)}):
            hub = SilentHub()
            d = Director(hub,'clear')
            d.select(0)
            first = d.stamps
            shot = d.shot.copy()
            d.key(ord('c'),{})
            d.key(ord('-'),{})
            d.key(27,{})
            self.assertEqual(d.stamps,first)
            d.key(ord('c'),{})
            d.key(13,{})
            self.assertEqual(len(d.profile['layers']),3)
            self.assertEqual(d.shot,shot)
            d.key(ord(']'),{})
            self.assertEqual(d.profile['minute'],1155)
            m = metadata()
            m.update(seek_stamp=d.seek,weather=hub.cache['weather','site'].copy(),
                     precipitation=hub.cache['precipitation','site'])
            m['weather']['clouds'] = hub.cache['clouds','site']
            self.assertTrue(sky.acknowledged(d.profile,m,d.stamps))
            m['weather']['clouds'] = dict(m['weather']['clouds'],t=first[1])
            self.assertFalse(d.resume_if_ready(m))
            self.assertFalse(sky.acknowledged(d.profile,m,d.stamps))
            d.key(ord('w'),{})
            self.assertIsNone(d.profile)
            self.assertNotIn('layers',hub.cache['clouds','site'])
