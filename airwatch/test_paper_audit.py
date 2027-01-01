import csv
from pathlib import Path
import shutil
import tempfile
import unittest

from .paper_audit import METRICS, audit, check_bins


class PaperAudit(unittest.TestCase):
    def test_denominators_are_distinct(self):
        rows = audit()
        self.assertEqual(rows['Fixed right 100 m | usable']['percent'], 100.)
        self.assertEqual(rows['New right 100 m | same reports']['denominator'], 6287)
        self.assertEqual(rows['New right 100 m | usable control']['denominator'], 11102)
        self.assertEqual(rows['New right 100 m | all scheduled']['denominator'], 15840)
        self.assertEqual(rows['New right 100 m | all scheduled']['count'], 5973)
        self.assertEqual(rows['Incremental at 4 s | step right 25 m']['count'], 3375)
        self.assertEqual(rows['Control by 8 s | quiet start']['denominator'], 3523)
        self.assertEqual(rows['Valid training omissions | motion']['count'], 292)
        self.assertEqual(rows['Qualifying signed series | pooled']['count'], 0)
        self.assertEqual(rows['Qualifying signed series | balanced']['denominator'], 64)
        self.assertEqual(rows['Ideal shift below 5 | along 25 m']['count'], 160)
        self.assertEqual(rows['Ideal shift below 5 | right 25 m']['count'], 0)
        self.assertEqual(len(rows), 65)
        for label, top, bottom in [('matched before control exclusion', 914, 3168),
                                   ('eligible passages', 3, 9),
                                   ('right warns and forward quiet per schedule', 878, 3168),
                                   ('right warns and forward quiet per eligible', 878, 894)]:
            r = rows['Five scenes | '+label]
            self.assertEqual((r['count'], r['denominator']), (top, bottom))
        for axis, held, n, steps, initial, changed in [('control', 436, 474, 171, 187, 15),
                                                      ('along', 408, 498, 197, 268, 28),
                                                      ('right', 2899, 2971, 3318, 3375, 458)]:
            for label, top, bottom in [('Persistent encounter '+axis+' | nominal events', held, n),
                                       ('Persistent by 4 s '+axis+' | nominal events', steps, initial),
                                       ('Persistent by 4 s '+axis+' | scheduled', steps, 5280),
                                       ('First time changed '+axis+' | persistent by 4 s', changed, steps)]:
                self.assertEqual((rows[label]['count'], rows[label]['denominator']), (top, bottom))
        self.assertEqual(rows['Training proximity within 50 ms']['count'], 1090)
        self.assertEqual(rows['Training proximity within 100 ms']['denominator'], 1179)
        self.assertEqual(rows['Camera A replay | exact frame outputs']['count'], 52494)
        self.assertEqual(rows['Extra exposures | available A']['count'], 64)

    def test_impossible_overlap_with_equal_totals(self):
        # Two windows warn three times each, the third just once. The busiest two
        # scenes can contain at most five of those seven warnings.
        hist = [0, 1, 0, 2, 0, 0]
        check_bins(hist, [3, 2, 1, 1, 0])
        with self.assertRaisesRegex(ValueError, 'infeasible recurrence'):
            check_bins(hist, [3, 3, 1, 0, 0])

    def test_corrupted_public_rows(self):
        cases = [('projection_sky', 'all_timed_response', '1'),
                 ('projection_sky', 'usable', '3100'),
                 ('projection_sky_overlap', 'in_2', '0'),
                 ('projection_sky_overlap', 'eligible_passages', '9'),
                 ('projection_sky_overlap', 'empty_omissions', '1'),
                 ('projection_sky_overlap', 'every_passages', '2'),
                 ('projection_sky_overlap', 'every_per_schedule', '0.5'),
                 ('projection_sky_overlap', 'omit_high', ''),
                 ('projection_geometry', 'nominal', '1'),
                 ('training_phase', 'within_50ms', '2000'),
                 ('training_phase', 'max_label_error_px', '0.5'),
                 ('single_replay', 'exact', '1'),
                 ('single_replay', 'gained_points', '34522'),
                 ('single_schedule', 'full_warnings', '15001'),
                 ('single_schedule', 'added_same_mask', '12345'),
                 ('projection_geometry', 'arm_min_range_m', '0'),
                 ('report_projection', 'matched_control', '9999'),
                 ('projection_support', 'changed_mask', '1'),
                 ('projection_thresholds', 'own_only_warning', '312'),
                 ('projection_thresholds', 'omit_low_coverage', '0.99999'),
                 ('projection_thresholds', 'balanced_min_m', '25'),
                 ('projection_thresholds', 'pooled_min_m', '100'),
                 ('projection_motion', 'original_flagged', '0'),
                 ('projection_refit', 'valid_omissions', '0'),
                 ('projection_refit', 'balanced_yield', 'nan'),
                 ('projection_onset', 'warning_median_s', '7.5'),
                 ('projection_onset', 'incremental_3s', '10000'),
                 ('projection_encounter', 'seen3_warn1', '0'),
                 ('projection_encounter', 'blocks_usable', '0'),
                 ('projection_interval', 'nominal', '101'),
                 ('projection_interval', 'persistent', '101'),
                 ('projection_interval', 'possible', '4'),
                 ('projection_interval', 'stable_pooled_pct', '0.5'),
                 ('projection_onset_interval', 'event_zero', '1'),
                 ('projection_onset_interval', 'lost_mask', '1'),
                 ('projection_onset_interval', 'span_7s', '2'),
                 ('projection_onset_interval', 'moved', '3'),
                 ('projection_onset_interval', 'deadline_s', '7'),
                 ('projection_onset_interval', 'start_ms', '-100')]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in {name for name, _, _ in cases}:
                shutil.copyfile(METRICS/(name+'.csv'), root/(name+'.csv'))
            self.assertEqual(audit(root), audit())
            for name, field, value in cases:
                with self.subTest(table=name, field=field):
                    path = root/(name+'.csv')
                    with path.open(newline='') as f:
                        rows = list(csv.DictReader(f))
                    target = rows[1] if field == 'pooled_min_m' else rows[0]
                    self.assertNotEqual(target[field], value)
                    target[field] = value
                    with path.open('w', newline='') as f:
                        writer = csv.DictWriter(f, fieldnames=rows[0])
                        writer.writeheader()
                        writer.writerows(rows)
                    with self.assertRaises(ValueError):
                        audit(root)
                    shutil.copyfile(METRICS/path.name, path)

    def test_incomplete_or_duplicate_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'report_projection.csv'
            lines = (METRICS/path.name).read_text().splitlines()
            for malformed in [lines[:-1], lines+[lines[-1]], [lines[0]+',axis', *lines[1:]]]:
                path.write_text('\n'.join(malformed))
                with self.assertRaises(ValueError):
                    audit(path.parent)
