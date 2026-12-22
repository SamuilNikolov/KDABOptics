"""Causal support and paired landing episode accounting."""
import unittest
from .low_gap import screen,audit,episode,validate
from .recordings import MODELS


def replay():
    frames = []
    for i in range(36):
        scores = dict.fromkeys(MODELS,0.)
        scores.update(DA62=.7 if i<5 else .53,DA42=.3 if i<5 else .47)
        o = dict(track=1,model_scores=scores,candidate='DA62',visual_model='DA62' if i<5 else None,
                 width_px=90.,clutter_check=None,startup_withheld=False,rechecked=False)
        frames.append(dict(t=i*.1,frame=i,observations=[o]))
    return frames


class GapTests(unittest.TestCase):
    def test_high_margin_direct_support(self):
        frames = replay()
        self.assertTrue(screen(frames,1.,.30)[30,1][-1])
        self.assertFalse(screen(frames,1.,.45)[30,1][-1])
        # One ordinary call has a gap of .20, insufficient for the additional guard.
        frames[0]['observations'][0]['model_scores'].update(DA62=.60,DA42=.40)
        self.assertTrue(screen(frames,1.)[30,1][-1])
        self.assertFalse(screen(frames,1.,.30)[30,1][-1])
        for v in (.15,1.1,float('nan')):
            with self.assertRaises(ValueError):
                screen(frames,1.,v)

    def test_high_margin_votes_expire_and_reset(self):
        frames = replay()
        for i in range(36,76):
            frames.append(dict(frame=i,t=i*.1,observations=[dict(frames[-1]['observations'][0])]))
        events = screen(frames,1.,.30)
        self.assertTrue(events[60,1][-1])
        self.assertFalse(events[61,1][-1])
        for i in range(11,16):
            frames[i]['observations'][0] = dict(frames[0]['observations'][0])
            frames[i]['observations'][0]['model_scores'] = dict(frames[0]['observations'][0]['model_scores'],
                                                                 DA62=.60,DA42=.40)
        frames[10]['observations'][0]['clutter_check'] = 'overlap'
        self.assertTrue(screen(frames,1.)[46,1][-1])
        self.assertFalse(screen(frames,1.,.30)[46,1][-1])

    def test_supported_only_after_direct_evidence(self):
        a = replay()
        data = screen(a,1.)
        self.assertFalse(data[29,1][-1])
        self.assertTrue(data[30,1][-1])
        self.assertIsNone(a[30]['observations'][0]['visual_model'])
        for key,value in [('rechecked',True),('startup_withheld',True),('clutter_check','overlap'),
                          ('width_px',40.)]:
            b = replay()
            b[30]['observations'][0][key] = value
            self.assertFalse(screen(b,1.)[30,1][-1])
        self.assertFalse(screen(a,.5)[30,1][-1])

    def test_reset_no_recursive_support(self):
        for i,k,v in [(3,'retained',True),(2,'sustained',True),(19,'clutter_check','uncertain_motion')]:
            frames = replay()
            frames[i]['observations'][0][k] = v
            if k=='sustained':
                with self.assertRaises(ValueError):
                    screen(frames,1.)
            else:
                self.assertFalse(screen(frames,1.)[35,1][-1])
        a = replay()
        a[-1]['t'] = a[-2]['t']
        with self.assertRaises(ValueError):
            screen(a,1.)

    def test_misses_and_wrong_labels(self):
        clock = [(i,i/30) for i in range(500)]
        events = {(146,1):(None,'DA42',.06,'withheld',True),
                  (149,2):('DA62','DA62',.15,'retained',False)}
        links = [dict(frame=i,track=k,match='target',reference='DA62',visual=v[0])
                 for (i,k),v in events.items()]
        totals,assigned = audit(events,links)
        self.assertEqual(totals[.05,'target_wrong'],1)
        self.assertEqual(totals[.075,'target_wrong'],0)
        rows = {r['floor']:r for r in episode(clock,assigned) if r['section']=='failure'}
        self.assertEqual(rows[.1]['missed'],62)
        self.assertEqual(rows[.1]['withheld'],1)
        self.assertEqual(rows[.05]['wrong'],1)
        self.assertEqual(rows[.05]['retained'],1)
        with self.assertRaises(ValueError):
            audit(events,links[:1])

    def test_cannot_release_over_a_veto(self):
        params = dict.fromkeys(('startup_margin','clutter_check','retain','sustain','recheck'),True)
        validate(params)
        for extra in (dict(motion_support=.5),dict(release_policy='half_rate'),dict(demand_fallback=True),
                      dict(sustain=False),dict(min_msl_m='0.0'),dict(min_msl_m=0.)):
            with self.assertRaises(ValueError):
                validate(dict(params,**extra))
