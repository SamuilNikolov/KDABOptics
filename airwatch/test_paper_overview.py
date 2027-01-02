"""The manuscript guide must distinguish window, encounter and model denominators."""
from pathlib import Path
import re
import unittest
from zipfile import ZipFile

from . import paper_overview as guide


ROOT = Path(__file__).resolve().parents[1]


class Overview(unittest.TestCase):
    def test_scheduled_warning_rates_and_losses(self):
        index = (ROOT/'docs/PAPER_EVIDENCE.md').read_text(encoding='utf8')
        front = index.split('### Optical selection')[0]
        message = guide.overview()
        signed = guide.scheduled_response(guide.read('report_projection')).splitlines()[1]
        self.assertIn(signed, front)
        self.assertIn(signed, message)
        for result in ('unshifted 756/15,840 (4.8%)', 'ahead 1,625/15,840 (10.3%)',
                       'behind 1,512/15,840 (9.5%)', 'right 11,102/15,840 (70.1%)',
                       'left 11,074/15,840 (69.9%)'):
            self.assertIn(result, signed)
        self.assertIn('756 + 920 − 51 = 1,625', front)
        self.assertIn('cleared 51 control warnings', message)
        for key in ('691/1,098', '691/5,280', '2,401/3,839', '2,401/5,280', '50.56%', '864'):
            self.assertIn(key, front)
            self.assertIn(key, message)

    def test_reject_changed_support_and_inconsistent_losses(self):
        for key, bad in [('matched', '11074'), ('lost_alerts', '0'), ('windows', '11102'),
                         ('matched_control', '755'), ('matched_warnings', '11102')]:
            with self.subTest(key=key):
                rows = guide.read('report_projection')
                guide.one(rows, profile='guarded', clock='shared', axis='right', shift_m=-25)[key] = bad
                with self.assertRaises(ValueError):
                    guide.scheduled_response(rows)

    def test_figure_index_follows_manuscript_and_package(self):
        index = (ROOT/'docs/PAPER_EVIDENCE.md').read_text(encoding='utf8')
        items = re.findall(r'^\d+\. \[Fig\. (\d+)\]\(\.\./paper/manuscript\.pdf#page=(\d+)\)'
                           r' · \x60(figures/\w+\.pdf)\x60', index, re.M)
        with ZipFile(ROOT/'paper/PLANS-LaTeX.zip') as package:
            order = re.findall(rb'\\input\{(sections/\w+)\}', package.read('main.tex'))
            sections = b'\n'.join(package.read(name.decode()+'.tex') for name in order)
            figures = re.findall(r'\\includegraphics(?:\[[^]]+\])?\{([^}]+)\}', sections.decode())
            self.assertCountEqual(figures, [name for name in package.namelist() if name.endswith('.pdf')])
        self.assertEqual(items, [(str(i), str(page), name) for i, (page, name) in
                                 enumerate(zip((4, 5, 8, 10), figures, strict=True), 1)])
        self.assertEqual(re.findall(r'^## Figure (\d+)$', index, re.M), ['1', '2', '3', '4'])
        self.assertEqual(re.findall(r'^## Supplementary plot of (\w+)$', index, re.M),
                         ['onset', 'availability'])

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
