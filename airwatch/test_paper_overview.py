"""The manuscript guide must distinguish window, encounter and model denominators."""
from pathlib import Path
import unittest

from . import paper_overview as guide


class Overview(unittest.TestCase):
    def test_denominators(self):
        message = guide.overview()
        readme = (Path(__file__).resolve().parents[1]/'paper/README.md').read_text(encoding='utf8')
        front = readme.split('## Verify the published evidence')[0]
        for phrase in ('15,840', '11,102', '756', '10,346', '920', '691/1,098', '2,401/3,839',
                       '691/5,280', '2,401/5,280', '5/11,102', '50.56%', '864'):
            self.assertIn(phrase, message)
            self.assertIn(phrase, front)
        for rate in ('62.93%', '62.54%', '13.09%', '45.47%'):
            self.assertIn(rate, message)
        self.assertIn('equal priors', message)
        self.assertIn('paper/verify.py', readme[:3000])
        self.assertIn('private recordings', readme[:3500])

    def test_missing_or_duplicate_control(self):
        schedule = guide.schedule
        counts, *_ = schedule.summarize(guide.read(schedule.TABLE), guide.read(schedule.GROUPS))
        rows = guide.read('report_projection')
        control = guide.one(rows, profile='guarded', clock='shared', axis='control', shift_m=0)
        for bad in ([r for r in rows if r != control], rows+[control]):
            with self.assertRaises(ValueError):
                guide.windows(bad, counts)
        control['matched_control'] = '755'
        with self.assertRaises(ValueError):
            guide.windows(rows, counts)

    def test_changed_windows_are_symmetric_difference(self):
        rows = guide.read('projection_age_equivalence')
        control = {'blocks_usable': 11102, 'blocks_warned': 756}
        self.assertEqual(guide.compare_age(rows, control), 5)
        guide.one(rows, profile='guarded', clock='shared', lag_ms=100)['rearward_only'] = '2'
        with self.assertRaises(ValueError):
            guide.compare_age(rows, control)

    def test_position_model_and_timing_baseline(self):
        ideal = guide.read('projection_ideal')
        data = guide.read('projection_time_information')
        key = dict(receipts=12, coordinates='xyz', lag_ms=100, contrast='velocity', schedule='received')
        row = guide.one(ideal, **key)
        self.assertEqual(guide.model(ideal, data), (864, float(row['correct_pct_mean'])))
        entry = guide.one(data, **key, shared_variance='0.5', sd_ms=100)
        entry['position_pct_mean'] = '50.56'
        with self.assertRaises(ValueError):
            guide.model(ideal, data)
        row['mean_error'] = '0.5'
        with self.assertRaises(ValueError):
            guide.model(ideal, guide.read('projection_time_information'))


if __name__ == '__main__':
    unittest.main()
