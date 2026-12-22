from copy import deepcopy
from unittest import TestCase

from .confidence_study import MODELS,screen,review
from .test_weather_fleet import trial


def observation(name='DA42',gap=.5,**kw):
    scores = dict.fromkeys(MODELS,0.)
    scores[name] = (1+gap)/2
    scores['DA62' if name=='DA42' else 'DA42'] = (1-gap)/2
    return dict(track=1,visual_model=name,model=name,candidate=name,model_scores=scores,**kw)


def stream(n):
    return [dict(frame=i,t=i/30,observations=[observation()]) for i in range(n)]


class StudyTests(TestCase):
    def test_causal_confirmation_and_age(self):
        data = stream(100)
        values = screen(data)
        self.assertEqual(screen(data[:12]),{k:v for k,v in values.items() if k[0]<12})
        self.assertIsNone(values[3,1]['history45'])
        self.assertEqual(values[4,1]['history45'],'DA42')
        self.assertIsNone(values[59,1]['spread45'])
        self.assertEqual(values[60,1]['spread45'],'DA42')
        self.assertIsNone(values[89,1]['delay3'])
        self.assertEqual(values[90,1]['delay3'],'DA42')

    def test_only_strong_direct_calls_confirm(self):
        for flag in ('retained','sustained','rechecked','clutter_check'):
            data = stream(5)
            data[-1]['observations'][0][flag] = True
            self.assertIsNone(screen(data)[4,1]['history30'])
        data = stream(7)
        data[-1]['observations'] = [observation(gap=.12,retained=True)]
        last = screen(data)[6,1]
        self.assertEqual(last['history45'],'DA42')
        self.assertIsNone(last['ordinary'])
        self.assertIsNone(last['gap30'])

    def test_spaced_support_expires_and_cannot_create_labels(self):
        data = stream(185)
        for f in data[61:]:
            f['observations'][0].update(retained=True)
        data[62]['observations'][0].update(model=None,visual_model=None)
        result = screen(data)
        self.assertIsNone(result[62,1]['spread30'])
        self.assertEqual(result[180,1]['spread30'],'DA42')
        self.assertIsNone(result[181,1]['spread30'])

    def test_reset_on_change_or_gap(self):
        for edit in ('leader','gap','clock','repeat'):
            data = stream(8)
            if edit=='leader':
                data[-1]['observations'] = [observation('DA62')]
            if edit=='gap':
                data[-1]['t'] += .2
            if edit=='clock':
                data[-1]['t'] = 0
            if edit=='repeat':
                data[-1]['observations'].append(observation())
            if edit in ('clock','repeat'):
                with self.assertRaises(ValueError):
                    screen(data)
            else:
                self.assertIsNone(screen(data)[7,1]['history30'])

    def test_projection_counts_do_not_change(self):
        scene,frames = trial()
        for f in frames:
            for o in f['observations']:
                o.update(candidate='DA42',model_scores=observation()['model_scores'])
        clip = ('DA42','landing','blue','test'),scene,frames
        totals,_ = review([clip])
        rows = {r['rule']:r for r in totals}
        self.assertEqual(rows['raw']['target_correct'],1)
        self.assertEqual(rows['raw']['secondary_wrong'],1)
        self.assertEqual(rows['history30']['target_withheld'],2)
        self.assertEqual(rows['history30']['target_missed'],1)
        self.assertEqual(rows['history30']['secondary_wrong'],0)
        with self.assertRaises(ValueError):
            review([clip,deepcopy(clip)])
