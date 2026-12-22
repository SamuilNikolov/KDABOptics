from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from .view_support import support
from .view_support_audit import angles,report


LENS = SimpleNamespace(model=1,w=960,h=540,f=5000.,eye=(0,0,0))


def frame(*labels):
    return dict(frame=1,t=1.,observations=[
        dict(track=i,ray_enu=[1.,0.,0.],width_px=100.,height_px=25.,
             center_px=[480.,270.],eye_enu=[0.,0.,0.],model=k,visual_model=k)
        for i,k in enumerate(labels)])


class ViewSupportTests(TestCase):
    def test_policies(self):
        for a,b,expected in [('DA42','DA62',(None,None,None)),('DA42','DA42',('DA42',)*3),
                             ('DA42',None,('DA42',None,'DA42')),(None,'DA62',(None,None,'DA62'))]:
            r = support(frame(a),frame(b),LENS,LENS)[0]
            self.assertEqual(r['raw'],a)
            self.assertEqual(r['link'],0)
            self.assertEqual((r['veto'],r['confirm'],r['fill']),expected)

    def test_refuse_ambiguous_support_in_both_directions(self):
        single,pair = frame('DA42'),frame('DA42','DA62')
        for a,b in [(single,pair),(pair,single),(single,frame())]:
            for row in support(a,b,LENS,LENS).values():
                self.assertIsNone(row['link'])
                self.assertIsNone(row['confirm'])
                self.assertEqual(row['veto'],row['raw'])

    def test_border_width_and_direction(self):
        for field,value in [('center_px',[35.,240.]),('width_px',40.),('ray_enu',[0.,1.,0.])]:
            detail = frame('DA42')
            detail['observations'][0][field] = value
            self.assertIsNone(support(frame('DA42'),detail,LENS,LENS)[0]['link'])

    def test_mismatched_clock_or_invalid_observation(self):
        a = frame('DA62')
        for b in (dict(a,t=1.01),dict(a,frame=2)):
            with self.assertRaises(ValueError):
                support(a,b,LENS,LENS)
        for field,value in [('eye_enu',[1.,0.,0.]),('eye_enu',[float('nan'),0.,0.]),
                            ('model','DA42'),('ray_enu',[2.,0.,0.]),
                            ('height_px',float('nan')),('width_px',0.)]:
            detail = frame('DA62')
            detail['observations'][0][field] = value
            with self.assertRaises(ValueError):
                support(a,detail,LENS,LENS)

    def test_angles_compare_same_links(self):
        self.assertIsNone(angles([])['wide_deg95'])
        r = angles([(.2,[1.,0.,0.],[3.,0.,0.]),(.4,[0.,1.,0.],[0.,3.,0.])])
        self.assertEqual((r['linked'],r['wide_deg95'],r['mean_ray_deg95']),(2,.39,0.))
        with self.assertRaises(ValueError):
            report([])

    def test_reference_disagreement_only_used_for_audit(self):
        def mocked(scene,frames,links_out):
            ref = 'DA42' if scene[1]=='DA42' else 'DA62'
            links_out.append(dict(frame=1,track=0,reference=ref,visual='DA62',match='target'))
            return {},{(1,ref):('wrong' if ref=='DA42' else 'correct',.2)}
        def scene(target):
            state = np.ones((2,3))
            view = SimpleNamespace(lenses={0:LENS})
            f = dict(frame('DA62'),compute_ms=10.,filter_ms=4.)
            return (view,target,{target:{'state':state}}),[f]
        group = dict(resize=scene('DA42'),center=scene('DA62'),fixed=scene('DA62'))
        with patch('airwatch.view_support_audit.measure',side_effect=mocked):
            data = report([(('DA42','departure','red'),group)])
        rows = [r for r in data['results'] if r['actor']=='all' and r['rule']=='confirm']
        self.assertEqual(len(rows),2)
        for r in rows:
            self.assertEqual((r['link_mismatch'],r['target_wrong'],r['target_withheld']),(1,1,0))
