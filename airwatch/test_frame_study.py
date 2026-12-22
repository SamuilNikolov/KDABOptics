"""A cut-off detection must never leak a geometry estimate when filtering is requested."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from .frame_study import counts,screens
from .recheck import check_frame,frame_clearance,check_floor
from .floor_study import compare
from types import SimpleNamespace
from .run import Analyzer,main


def observation(x,y=50.):
    return dict(track=1,center_px=[x,y],width_px=40.,height_px=12.,model='DA62',
                candidate='DA62',visual_model='DA62',metric={'range_m':20},size_range_m=15.,
                attitude={'roll':0.},retained=True,sustained=True,ray_enu=[1.,0.,0.])


class FrameTests(unittest.TestCase):
    def test_height_uses_approximate_msl(self):
        o = observation(50)
        o['metric'].update(approx_msl_m=0.,ellipsoid_m=-28.)
        check_floor(o,0.)
        self.assertEqual(o['visual_model'],'DA62')
        check_floor(o,.1)
        self.assertTrue(o['below_floor'])
        for k in ('model','visual_model','family','metric','attitude'):
            self.assertIsNone(o[k])
        for k in ('retained','sustained','size_range_m'):
            self.assertNotIn(k,o)
        self.assertEqual(o['candidate'],'DA62')
        self.assertEqual(o['ray_enu'],[1.,0.,0.])

    def test_height_without_position(self):
        o = observation(50)
        o['metric'] = None
        check_floor(o,0.)
        self.assertEqual(o['visual_model'],'DA62')
        with self.assertRaises(ValueError):
            check_floor(o,float('nan'))
        o['metric'] = dict(approx_msl_m=float('inf'))
        with self.assertRaises(ValueError):
            check_floor(o,0.)
        with self.assertRaises(ValueError):
            Analyzer({0:None,1:None},min_msl_m=0.)
        with patch('sys.argv',['airwatch.run','--pid','1','--min-msl-m','0']),patch('airwatch.run.run') as run:
            main()
            self.assertEqual(run.call_args.args[0].min_msl_m,0.)

    def test_combined_checks(self):
        frames,links = [],[]
        for i,(x,h) in enumerate([(50,-1),(50,0),(23,3),(24,-1)]):
            o = observation(x)
            o['metric']['approx_msl_m'] = h
            frames.append(dict(frame=i,observations=[o]))
            links.append(dict(frame=i,track=1,match='secondary',reference='DA62',visual='DA62'))
        original = deepcopy(frames)
        rows = list(compare(frames,SimpleNamespace(w=100,h=100),links))
        self.assertEqual({r['policy']:r['secondary_correct'] for r in rows},
                         dict(off=4,sea=2,margin10=3,both10=1,margin25=2,both25=1))
        self.assertEqual(original,frames)

    def test_symmetric_pixel_centers(self):
        for x in (19.5,79.5):
            o = observation(x)
            self.assertEqual(frame_clearance(o,100,100),0.)
            check_frame(o,100,100,0.)
            self.assertEqual(o['model'],'DA62')
        for y in (5.5,93.5):
            self.assertEqual(frame_clearance(observation(50,y),100,100),0.)
        self.assertEqual(frame_clearance(observation(29.5),100,100),.25)

    def test_clear_dependents(self):
        o = observation(81.)
        check_frame(o,100,100,0.)
        self.assertTrue(o['frame_limited'])
        for key in ('model','visual_model','metric','attitude','family','conditional_span_m'):
            self.assertIsNone(o[key])
        for key in ('sustained','retained','size_range_m'):
            self.assertNotIn(key,o)
        self.assertEqual(o['ray_enu'],[1.,0.,0.])
        self.assertEqual(o['candidate'],'DA62')

    def test_count_outputs(self):
        frames = [dict(frame=i,observations=[observation(x)]) for i,x in enumerate([19.,21.,26.,50.])]
        original = deepcopy(frames)
        links = [dict(frame=i,track=1,match=role,reference=ref,visual='DA62')
                 for i,(role,ref) in enumerate([('edge',None),('secondary','DA62'),
                                                ('target','DA42'),('unexplained',None)])]
        data = screens(frames,100,100)
        rows = list(counts(data,links))
        self.assertEqual([r['edge_calls'] for r in rows],[1,0,0,0])
        self.assertEqual([r['secondary_metrics'] for r in rows],[1,1,0,0])
        self.assertEqual([r['target_wrong'] for r in rows],[1,1,1,0])
        self.assertEqual([r['unexplained_calls'] for r in rows],[1]*4)
        self.assertEqual(frames,original)
        with self.assertRaises(ValueError):
            list(counts(data,links[:-1]))
        with self.assertRaises(ValueError):
            list(counts(data,links+[links[-1]]))

    def test_reject_invalid(self):
        for x in (-1.,.51,float('nan')):
            with self.assertRaises(ValueError):
                Analyzer({0:None},frame_margin=x)
        with self.assertRaises(ValueError):
            frame_clearance(observation(float('nan')),100,100)
        with patch('sys.argv',['airwatch.run','--pid','1','--frame-margin','0']),patch('airwatch.run.run') as run:
            main()
            self.assertEqual(run.call_args.args[0].frame_margin,0.)
        with patch('sys.argv',['airwatch.run','--pid','1','--frame-margin','.1','--ring']),patch('sys.stderr'),self.assertRaises(SystemExit):
            main()
