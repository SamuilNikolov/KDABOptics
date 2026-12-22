from unittest import TestCase

from .fixed_audit import audit,MODES
from .test_weather_fleet import trial


def example():
    group = {mode:trial() for mode in MODES}
    for scene,frames in group.values():
        for f in frames:
            f.update(compute_ms=15.,filter_ms=2.)
    # At index 1 center clips the target and fixed loses it completely.
    for mode in ('center','fixed'):
        group[mode][0][2]['DA42']['visible'][1] = False
    group['fixed'][0][2]['DA42']['partial'][1] = False
    # An additional camera-specific loss on a jointly projected exposure.
    group['fixed'][1][0]['observations'].pop(0)
    return ('DA42','landing','blue'),group


class AuditTests(TestCase):
    def test_distinct_projection_and_localization_counts(self):
        report = audit([example()])
        coverage = {r['mode']:r for r in report['coverage'] if r['actor']==r['coat']=='all'}
        self.assertEqual(coverage['resize']['missed'],1)
        self.assertEqual(coverage['resize']['projected'],3)
        self.assertEqual(coverage['center']['partial'],1)
        self.assertEqual(coverage['center']['missed'],0)
        self.assertEqual(coverage['fixed']['outside'],1)
        self.assertEqual(coverage['fixed']['missed'],1)
        self.assertEqual(coverage['fixed']['secondary_wrong'],1)
        self.assertEqual(len(report['errors']),3)
        paired = {r['mode']:r for r in report['paired'] if r['role']=='target'}
        for row in paired.values():
            self.assertEqual((row['projected'],row['paired'],row['abstained']),(2,1,1))
            self.assertAlmostEqual(row['paired_deg95'],60.)
        self.assertEqual(paired['fixed']['lost'],1)
        self.assertEqual(paired['center']['lost'],0)

    def test_no_shared_secondary_does_not_invent_an_angle(self):
        key,group = example()
        group['center'][0][2]['DA62']['visible'][:] = False
        report = audit([(key,group)])
        secondary = [r for r in report['paired'] if r['role']=='secondary']
        self.assertTrue(secondary)
        self.assertTrue(all(r['paired_deg95'] is None and r['projected']==0 for r in secondary))

    def test_mismatched_clock_and_repeated_clip(self):
        key,group = example()
        group['fixed'][1][-1]['t'] += .01
        with self.assertRaisesRegex(ValueError,'times'):
            audit([(key,group)])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            audit([example(),example()])
        with self.assertRaisesRegex(ValueError,'empty'):
            audit([])

    def test_missing_mode_or_changed_label(self):
        key,group = example()
        group['center'][1][0]['observations'][0]['model'] = 'B739'
        with self.assertRaisesRegex(ValueError,'override'):
            audit([(key,group)])
        del group['center']
        with self.assertRaisesRegex(ValueError,'missing camera'):
            audit([(key,group)])
