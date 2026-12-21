"""Reject partial updates and avoid mutating any unrelated command clock."""
import copy,json,unittest
from unittest.mock import Mock
import bridge
from ring_control import recipe,packet,next_stamp,push

spec=dict(t=4,fields=[120,145,135,110,105,90],pitch=25,phase=-6,radius_m=.12,ev=14,projection='equisolid')
class Layout(unittest.TestCase):
    def setUp(self):
        self.h=bridge.Hub()
        self.h.sock.close()
        self.h.sock=Mock()
    def test_fresh(self):
        obj=recipe(spec)
        msg=push(self.h,obj,bridge.validate)
        self.h.sock.sendto.assert_called_once()
        data,target=self.h.sock.sendto.call_args.args
        self.assertEqual(target,('127.0.0.1',49008))
        self.assertLess(len(data),4096)
        self.assertEqual(json.loads(data),msg)
        self.assertEqual(len(self.h.cache),13)
        self.assertEqual(len(self.h.history),1)
        self.assertEqual(next_stamp({'last_received':list(self.h.cache.values())}),5)
        self.assertAlmostEqual(self.h.cache['camera','cam1']['heading'],54)
        self.assertEqual(self.h.cache['calibration','cam1']['fov'],145)
        with self.assertRaises(ValueError):self.h.push('lens','cam5',dict(t=4,fov=120,ev=8))
        with self.assertRaises(ValueError):self.h.push('camera','cam0',dict(t=3,forward=1,right=1,up=0,roll=0,pitch=0,heading=0))
        self.assertEqual(self.h.sock.sendto.call_count,1)
    def test_clock(self):
        self.h.push('lens','cam5',dict(t=10,fov=80,ev=14))
        before=copy.deepcopy(self.h.cache)
        for t in [0,9.99,10]:
            with self.assertRaises(ValueError):push(self.h,recipe(dict(spec,t=t)),bridge.validate)
            self.assertEqual(self.h.cache,before)
        self.assertEqual(self.h.sock.sendto.call_count,1)
        push(self.h,recipe(dict(spec,t=11)),bridge.validate)
        with self.assertRaises(ValueError):push(self.h,recipe(dict(spec,t=11)),bridge.validate)
        self.assertEqual(self.h.sock.sendto.call_count,2)
    def test_fields(self):
        for item in [dict(t=True),dict(phase=float('nan')),dict(pitch=-91),dict(radius_m=-.01),
                     dict(fields=[88]*7),dict(fields=[70]*5+[False]),dict(projection='custom'),
                     dict(ev=25),dict(unknown=True),dict(projection='orthographic',fields=[180]*6)]:
            with self.assertRaises(ValueError):recipe(dict(spec,**item))
        for field,value in [('k1',-2),('k2',float('nan')),('focal_norm',.001),('cx_norm',1.1),
                            ('fov',29.99),('ev',False),('heading',361),('right',11),('pitch',91),('id','cam4')]:
            obj=recipe(spec)
            obj['cameras'][-1][field]=value
            with self.assertRaises(ValueError):push(self.h,obj,bridge.validate)
        self.assertFalse(self.h.cache)
        self.h.sock.sendto.assert_not_called()
    def test_network_failure(self):
        self.h.sock.sendto.side_effect=OSError()
        with self.assertRaises(OSError):push(self.h,recipe(spec),bridge.validate)
        self.assertFalse(self.h.cache)
    def test_round_trip(self):
        for profile in ('equidistant','equisolid','stereographic','orthographic'):
            c=recipe(dict(spec,projection=profile))
            msg,data,members=packet(c,bridge.validate)
            self.assertEqual(json.loads(data),msg)
            self.assertEqual(len(members),12)
            self.assertEqual(len(c['cameras'][0]),15)
if __name__=='__main__':unittest.main()
