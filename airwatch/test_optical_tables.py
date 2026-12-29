"""Public regression tests for camera calibration, coverage and real landmark tables."""
from statistics import mean
import unittest

from .test_clock_tables import table


class OpticalTables(unittest.TestCase):
    def test_available_exposures_and_fit_accounting(self):
        gaps = table('acquisition_gaps', 'mode aircraft sky', 30)
        recovered = table('witness_gate', 'mode aircraft sky policy', 180)
        for key, row in gaps.items():
            self.assertEqual(sum(int(row[k]) for k in ('no_image', 'outside', 'registration', 'neither',
                'no_a', 'no_b', 'other_a', 'rejected', 'other_b', 'wrong_pair', 'locked')), int(row['post_lock']))
            self.assertEqual(int(row['post_lock'])+int(row['first_slot']), 480)
            self.assertEqual(sum(int(v) for k, v in row.items() if k.startswith('fits_')), 131)
            self.assertEqual(row['fits_supported'], recovered[(*key, 'locked')]['supported'])
        for (mode, actor, sky, policy), row in recovered.items():
            old = recovered[mode, actor, sky, 'locked']
            for metric, gained, lost in [('supported', 'gained_n', 'lost'),
                                         ('available', 'new_available', 'lost_windows')]:
                self.assertEqual(int(row[metric])-int(old[metric]), int(row[gained])-int(row[lost]))

    def test_substitution_and_recovered_controls(self):
        recovered = table('witness_gate', 'mode aircraft sky policy', 180)
        shifts = table('substitution', 'mode dx_px dy_px policy', 168)
        anchors = table('restored_depth', 'mode scenario arm method', 66)
        for mode in ('similarity', 'trim'):
            original = recovered[mode, 'A320neo', 'cold-front', 'bearing']
            for other in (shifts[mode, '0', '0', 'primary'], anchors[mode, 'same', 'shared', 'anchor']):
                for k in ('supported', 'available', 'false', 'forward', 'backward'):
                    self.assertEqual(original[k], other[k])
            # A strict screen that rejects the unmodified replacement has no clean observations.
            strict = shifts[mode, '0', '0', 'both05']
            self.assertEqual((strict['accepted'], strict['available']), ('0', '0'))

    def test_depth_clocks_and_preset_mapping(self):
        depth = table('anchor_depth', 'rig aircraft sky scenario method', 1320)
        sky = table('sky_transfer', 'sky method preset', 64)
        for (scene, method, setting), row in sky.items():
            if setting in ('known', 'pooled') or setting == scene:
                k = method if setting == 'pooled' else 'sky_'+method
                other = depth['moving', 'all', scene, 'same', k]
                for key in ('supported', 'all_position_m', 'available', 'false', 'forward', 'backward'):
                    self.assertEqual(row[key], other[key])
        for (rig, actor, scene, case, method), row in depth.items():
            base = depth[rig, actor, scene, case, 'cap4']
            self.assertLessEqual(int(row['paired']), min(int(row['supported']), int(base['supported'])))
            self.assertLessEqual(int(row['matched']), min(int(row['available']), int(base['available'])))
            self.assertEqual(int(row['scheduled']), 131*int(row['takes']))
            self.assertEqual(int(row['windows']), 288*int(row['takes']))
            for k in ('forward', 'backward'):
                self.assertLessEqual(int(row[k])+int(row[k+'_reverse']), int(row['available']))
            self.assertEqual(row['all_position_m'], depth[rig, actor, scene, 'same', method]['all_position_m'])

    def test_reconstruct_passage_effects(self):
        depth = table('anchor_depth', 'rig aircraft sky scenario method', 1320)
        groups = table('depth_groups', 'rig method scenario arm metric', 704)
        for (rig, method, case, arm, metric), row in groups.items():
            self.assertEqual(sum(int(row[k]) for k in ('lower', 'higher', 'unchanged')),
                             int(row['usable_passages']))
            self.assertAlmostEqual(float(row['current'])-float(row['reference']), float(row['change']), places=6)
            if method == 'cap4':
                self.assertEqual(float(row['change']), 0.)
                self.assertEqual(float(row['pooled_change']), 0.)
            if rig != 'moving' or metric != 'position_m':
                continue
            effects = []
            for actor in ('A320neo', 'B739', 'C172P', 'DA42', 'DA62'):
                r = depth[rig, actor, 'all', 'same', method]
                effects.append(float(r['paired_position_m'])-float(r['prior_position_m']))
            dropped = [mean(effects[:j]+effects[j+1:]) for j in range(len(effects))]
            for k, value in [('change', mean(effects)), ('omit_pass_min', min(dropped)),
                             ('omit_pass_max', max(dropped))]:
                self.assertAlmostEqual(value, float(row[k]), delta=.000011)
        # The paired window change must reverse sign when passages receive equal weight.
        r = groups['moving', 'sky_huber', 'same', 'shared', 'backward_matched_pct']
        self.assertLess(float(r['change']), 0.)
        self.assertGreater(float(r['pooled_change']), 0.)

    def test_real_clip_choices(self):
        rank = table('rear_rank', 'test selection method', 20)
        symmetric = table('rear_symmetry', 'source selection method', 28)
        for (source, selection, method), r in rank.items():
            base = rank[source, selection, 'original']
            self.assertEqual(sum(int(r[k]) for k in ('correct', 'wrong', 'withheld')), 19)
            self.assertLessEqual(int(r['correct']), int(r['possible']))
            self.assertEqual(int(r['correct'])-int(base['correct']),
                int(r['fixed'])-int(r['damaged'])+int(r['new_correct'])-int(r['lost_correct']))
            if method in ('original', 'cores'):
                for k in ('issued', 'correct', 'strict', 'spacing_mae_pct'):
                    self.assertEqual(r[k], symmetric[source, selection, method][k])
