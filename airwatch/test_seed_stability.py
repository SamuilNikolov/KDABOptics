"""Synthetic completed-job checks for the fixed-clip seed comparison."""
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .seed_stability import MODELS,MODES,OUTCOMES,analyze
from .score import table
from .weather_follow import tasks,metrics


class SeedStabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'follow').mkdir()
        self.families = ('Twin','Standard')
        for family,seed in product(self.families,(811,812)):
            self.write(family,seed)

    def write(self,family,seed,**change):
        name = f'LiveRate{family}{seed}'
        folder = self.root/name
        folder.mkdir(exist_ok=True)
        rows = [dict(clip=f'WX_Heavy_{phase}/{actor}',actor=actor,stride=1,sweep='timed',runway='',
                     method='silhouette',normalized=False,crop_mode='native',history_s=1.2,ms95=10,
                     frames=10,found=9,visual_identified=7,visual_correct=7)
                for actor,phase in product(MODELS,MODES)]
        target = next(r for r in rows if r['clip']=='WX_Heavy_departure/DA62')
        target.update(visual_correct=4 if seed==812 else 6)
        target.update(change)
        table(folder/'summary.csv',rows[::-1] if seed==812 else rows)
        cmd = dict(tasks({f'Robust{seed}_detector',f'{family}{seed}_outline',
                          f'Edge{seed}_segment',f'Standard{seed}_segment'}))[name]
        marker = self.root/'follow'/(name+'.json')
        marker.write_text(json.dumps(dict(args=cmd,metrics=metrics(folder,False),completed='done')))
        return marker

    def test_only_shared_seeds_and_fixed_denominators(self):
        self.write('Twin',813)
        self.write('Standard',813).unlink()
        self.write('Twin',814)
        self.write('Standard',814)
        (self.root/'LiveRateStandard814'/'summary.csv').write_text('clip,actor\n')
        summary,detail = analyze(self.root,self.families)
        self.assertEqual({row['seed'] for row in detail},{811,812})
        scopes = {(r['family'],r['actor'],r['phase']):r for r in summary}
        self.assertEqual(len(scopes),14)
        total = scopes['Twin','all','all']
        self.assertEqual((total['clips'],total['visible_per_seed']),(10,100))
        self.assertAlmostEqual(total['correct_rate_mean'],.68)
        delta = scopes['Twin','DA62','departure']
        self.assertEqual(delta['worst_seed'],812)
        self.assertEqual(delta['most_wrong_seed'],812)
        self.assertEqual(delta['correct_rate_min'],.4)
        self.assertEqual(delta['correct_rate_max'],.6)
        self.assertEqual(delta['wrong_rate_max'],.3)
        for r in detail:
            self.assertEqual(sum(r[k] for k in OUTCOMES),r['visible'])
            self.assertAlmostEqual(sum(r[k+'_rate'] for k in OUTCOMES),1.)

    def test_explicit_seed_selection(self):
        for family in self.families:
            self.write(family,813)
        summary,detail = analyze(self.root,self.families,[813,811])
        self.assertEqual({r['seed'] for r in detail},{811,813})
        self.assertEqual(summary[0]['seeds'],'811 813')
        for invalid in [[811,811],[811,814]]:
            with self.assertRaisesRegex(ValueError,'unique and complete'):
                analyze(self.root,self.families,invalid)

    def test_mismatched_clips_and_counts(self):
        for change in (dict(frames=11),dict(clip='WX_Heavy_departure/other')):
            self.write('Standard',812,**change)
            with self.assertRaisesRegex(ValueError,'unmatched'):
                analyze(self.root,self.families)

    def test_invalid_or_stale_counts(self):
        self.write('Standard',812,found=5)
        with self.assertRaisesRegex(ValueError,'invalid decision'):
            analyze(self.root,self.families)
        marker = self.write('Standard',812)
        info = json.loads(marker.read_text())
        info['metrics']['all']['correct'] -= 1
        marker.write_text(json.dumps(info))
        with self.assertRaisesRegex(ValueError,'stale'):
            analyze(self.root,self.families)

    def test_reserve_or_wrong_seed_command_rejected(self):
        for old,new in [('WX_Heavy','WX_ReserveLight'),('Robust811','Robust812')]:
            marker = self.write('Twin',811)
            marker.write_text(marker.read_text().replace(old,new))
            with self.assertRaisesRegex(ValueError,'unexpected follow command'):
                analyze(self.root,self.families)

    def test_single_seed_cannot_measure_variation(self):
        (self.root/'follow'/'LiveRateTwin812.json').unlink()
        with self.assertRaisesRegex(ValueError,'two completed seeds'):
            analyze(self.root,self.families)


if __name__=='__main__':
    unittest.main()
