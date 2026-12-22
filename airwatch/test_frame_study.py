"""A cut-off detection must never leak a geometry estimate when filtering is requested."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from .frame_study import counts,screens
from .recheck import check_frame,frame_clearance
from .run import Analyzer,main


def observation(x,y=50.):
    return dict(track=1,center_px=[x,y],width_px=40.,height_px=12.,model='DA62',
                candidate='DA62',visual_model='DA62',metric={'range_m':20},size_range_m=15.,
                attitude={'roll':0.},retained=True,sustained=True,ray_enu=[1.,0.,0.])


class FrameTests(unittest.TestCase):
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
