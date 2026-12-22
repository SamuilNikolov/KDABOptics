"""Offline checks for the optional early decision filter."""
import unittest

from .decision_age import screen,verify_replay
from .recordings import MODELS
from .recheck import StartupMargin,early_margin


def observation(ident,label='DA42',top=.65):
    scores = dict.fromkeys(MODELS,0.)
    scores.update(DA42=top,DA62=1-top)
    return dict(track=ident,visual_model=label,model=label,model_scores=scores,
                metric={'range_m':200},attitude={},size_range_m=200,ray_enu=[1.,0.,0.])


class StartupTests(unittest.TestCase):
    def test_retention_requires_evidence(self):
        from .retention import Retention
        rule = Retention()
        obs = dict(observation(1,top=.56),candidate='DA42',width_px=95.,clutter_check=None)
        strong = dict(obs,model_scores=observation(1,top=.8)['model_scores'])
        for i in range(4):
            self.assertIsNone(rule.step(strong,i*.05,'DA42',2/3))
        self.assertIsNone(rule.step(obs,.2,'',2/3))
        rule.step(strong,.25,'DA42',2/3)
        self.assertAlmostEqual(rule.step(obs,.3,'',2/3),.12)
        self.assertIsNone(rule.step(dict(obs,clutter_check='overlap'),.35,'',2/3))
        self.assertIsNone(rule.step(dict(obs,width_px=88.),.4,'',2/3))
        self.assertIsNone(rule.step(dict(obs,track=2),.45,'',2/3))
        for i in range(5,18):
            self.assertAlmostEqual(rule.step(obs,i*.1,'',2/3),.12)
        self.assertIsNone(rule.step(obs,1.8,'',2/3))

    def test_verify_retention(self):
        from .retention import verify_replay
        original = dict(observation(1,None),center_px=[76.,21.],width_px=90.)
        released = dict(original,visual_model='DA42',retained=True)
        source = [dict(frame=1,t=2.,observations=[original])]
        replay = [dict(frame=1,t=2.,observations=[released])]
        proposals = [{1:('','DA42',.105)}]
        self.assertEqual(verify_replay(source,replay,proposals),1)
        with self.assertRaisesRegex(ValueError,'decision mismatch'):
            verify_replay(source,replay,[{1:('','DA42',.09)}])
        released['track'] = 3
        with self.assertRaisesRegex(ValueError,'evidence'):
            verify_replay(source,replay,proposals)

    def test_paint_pairs(self):
        from .paint_pairs import COATS,compare
        base = {('DA42','departure','baseline',c):[(0,1,'DA42'),(.1,None,'')] for c in COATS}
        v = base.copy()
        blue = ('DA42','departure','baseline','blue')
        v[blue] = [(0,1,'DA62'),(.1,None,'')]
        row, = compare(base,v)
        self.assertEqual(row['missed'],5)
        self.assertEqual(row['variant_abstained'],0)
        self.assertEqual((row['base_all_correct'],row['variant_all_correct']),(1,0))
        self.assertEqual((row['lost'],row['gained'],row['new_errors']),(1,0,1))
        self.assertEqual(row['variant_paint_wrong_with_controls'],1)
        self.assertEqual(row['variant_repeat_changes'],0)
        rev, = compare(v,base)
        self.assertEqual((rev['gained'],rev['removed_errors']),(1,1))
        for bad in [(0,2,'DA62'),(.003,1,'DA62')]:
            v[blue] = [bad,(.1,None,'')]
            with self.assertRaisesRegex(ValueError,'clocks or localized'):
                list(compare(base,v))

    def test_live_and_replay(self):
        gate = StartupMargin()
        frames = []
        expected = []
        for t,tracks in [(0.,[1]),(.5,[1,2]),(1.,[1,2]),(1.5,[1,2])]:
            obs = [observation(i) for i in tracks]
            frames.append(dict(t=t,observations=[dict(o) for o in obs]))
            gate.step(obs,t,tracks)
            expected.append({o['track']:o['visual_model'] or '' for o in obs})
            for o in obs:
                if o['startup_withheld']:
                    self.assertIsNone(o['metric'])
                    self.assertIsNone(o['attitude'])
                    self.assertNotIn('size_range_m',o)
                    self.assertEqual(o['ray_enu'],[1.,0.,0.])
        actual = [{k:v['ramp'] for k,v in f.items()} for f in screen(frames)]
        self.assertEqual(expected,actual)
        self.assertEqual(actual[2],{1:'DA42',2:''})
        gate.step([],2.,[])
        self.assertFalse(gate.starts)

    def test_never_upgrades(self):
        gate = StartupMargin()
        a,b = observation(1,top=.9),observation(2,None,.95)
        gate.step([a,b],1.,[1,2])
        self.assertEqual(a['visual_model'],'DA42')
        self.assertIsNone(b['visual_model'])
        self.assertFalse(b['startup_withheld'])
        self.assertFalse(early_margin({'a':.6,'b':.4},0.))
        self.assertTrue(early_margin({'a':.6,'b':.4},1.5))

    def test_verify_all_tracks(self):
        source = dict(observation(1),center_px=[30.,21.],width_px=90.)
        changed = source.copy()
        StartupMargin().step([changed],0.,[1])
        frames = [dict(frame=0,t=0.,observations=[source])]
        result = [dict(frame=0,t=0.,observations=[changed])]
        self.assertEqual(verify_replay(frames,result,screen(frames)),1)
        changed['center_px'] = [31.,21.]
        with self.assertRaisesRegex(ValueError,'evidence'):
            verify_replay(frames,result,screen(frames))
        with self.assertRaises(ValueError):
            verify_replay(frames,[],screen(frames))

    def test_rejects_invalid_history(self):
        frame = dict(t=0.,observations=[observation(1)])
        with self.assertRaises(ValueError):
            list(screen([frame,frame]))
        with self.assertRaises(ValueError):
            list(screen([dict(t=1.,observations=[observation(1),observation(1)])]))
        with self.assertRaises(ValueError):
            list(screen([dict(t=1.,observations=[observation(1,'DA62')])]))
