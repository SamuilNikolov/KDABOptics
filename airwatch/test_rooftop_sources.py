from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .rooftop_sources import ROLES, OTHER_EVENTS, index_sources, load, main, reason, source_audit


EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
MANIFEST = EXAMPLES/'synthetic_rooftop_v2.json'
REGISTER = EXAMPLES/'synthetic_timing_sources.json'


class TimingSources(unittest.TestCase):
    def setUp(self):
        self.data = load(MANIFEST)
        self.register = load(REGISTER)
        self.segment = self.data['segments'][0]
        self.updates = self.segment['encounters'][0]['updates']
        self.sources = self.register['sources']

    def run_audit(self):
        before = deepcopy((self.data, self.register))
        report = source_audit(self.data, self.register)
        self.assertEqual((self.data, self.register), before)
        self.assertEqual(report['original_bounded_windows'], 3)
        info = report['screened']['manifest']
        self.assertEqual(info['counts']['windows'], 3)
        return report, info['counts']

    def test_only_declared_event_matches(self):
        for event in ROLES + OTHER_EVENTS:
            for role in ROLES:
                source = dict(self.sources[0], event=event)
                self.assertEqual(reason(source, role), None if event == role else 'different_event')

    def test_shared_reference_never_shrinks_bounds(self):
        report, counts = self.run_audit()
        self.assertEqual(report['checked'], dict(zip(ROLES, (1, 1, 6, 6))))
        self.assertEqual(report['withheld'], {})
        self.assertEqual(report['shared_clock_segments'],
                         {'exposure/first_receipt': 1, 'first_receipt/age_at_first_receipt': 1})
        self.assertEqual((counts['bounded_pair'], counts['bounded_windows']), (12, 3))
        self.sources[2]['clock_groups'].append('reference')
        altered, new = self.run_audit()
        self.assertEqual(altered['shared_clock_segments']['exposure/position_epoch'], 1)
        self.assertEqual(altered['shared_clock_segments']['first_receipt/position_epoch'], 1)
        self.assertEqual(new, counts)

    def test_consequences_of_missing_sources(self):
        for j in range(4):
            saved = self.sources.pop(j)
            report, counts = self.run_audit()
            self.assertEqual(report['withheld'], {ROLES[j]+'/unregistered': 1 if j < 2 else 6})
            self.assertFalse(report['screened']['manifest']['complete_for_review'])
            self.assertEqual(counts.get('bounded_pair', 0), 0 if j < 2 else 6)
            self.assertEqual(counts['bounded_windows'], 0 if j < 2 else 3)
            self.sources.insert(j, saved)
        self.sources[2:] = []
        _, counts = self.run_audit()
        self.assertEqual((counts['unknown_epoch'], counts['bounded_windows']), (12, 0))

    def test_mislabeled_records_and_unknown_dependence(self):
        for i, patch, code in [
                (0, dict(event='publication'), 'different_event'),
                (1, dict(event='transmission'), 'different_event'),
                (2, dict(event='exposure'), 'different_event'),
                (2, dict(event='first_receipt'), 'different_event'),
                (3, dict(independent_of_target_fit=False), 'target_dependence_unresolved'),
                (3, dict(independent_of_target_fit=None), 'target_dependence_unresolved'),
                (3, dict(uncertainty='standard_deviation'), 'no_outer_bound'),
                (3, dict(clock_groups=None), 'undocumented_clocks')]:
            saved = self.sources[i]
            self.sources[i] = dict(saved, **patch)
            report, counts = self.run_audit()
            self.assertEqual(report['withheld'], {ROLES[i]+'/'+code: 1 if i < 2 else 6})
            self.assertEqual(counts.get('bounded_pair', 0), 0 if i < 2 else 6)
            self.sources[i] = saved

    def test_invalid_last_update_still_occupies_slot(self):
        update = dict(key='extra', receipt_us=2900000,
                      timing=dict(self.updates[0]['timing'], record=self.sources[1]['record']))
        self.updates.insert(1, update)
        self.updates.insert(2, dict(update, receipt_us=3000000, timing=None))
        report, counts = self.run_audit()
        self.assertEqual(report['withheld'], {'position_epoch/different_event': 1})
        self.assertEqual((counts['duplicates'], counts['unknown_epoch'], counts['bounded_pair']), (1, 1, 11))
        self.updates[2]['timing'] = dict(update['timing'])
        with self.assertRaises(ValueError):
            source_audit(self.data, self.register)

    def test_three_conflicts_remove_one_window(self):
        for i, update in enumerate(self.updates[:3]):
            update['timing']['record'] = self.sources[i%2]['record']
        report, counts = self.run_audit()
        self.assertEqual(sum(report['withheld'].values()), 3)
        self.assertEqual((counts['unknown_epoch'], counts['bounded_pair'], counts['bounded_windows']), (3, 9, 2))

    def test_examples_in_protocol(self):
        body = (EXAMPLES.parent/'ROOFTOP_SOURCES.md').read_text(encoding='utf8')
        saved = deepcopy(self.register)
        for description, missing, change in (
                ('All four sources documented', (), None),
                ('Remove the age record', (3,), None),
                ('Label the epoch source as first receipt', (), (2, 'event', 'first_receipt')),
                ('Remove both position timing sources', (2, 3), None),
                ('Describe the camera allowance only as a standard deviation', (),
                 (0, 'uncertainty', 'standard_deviation'))):
            self.register = deepcopy(saved)
            items = self.register['sources']
            if change:
                i, name, value = change
                items[i][name] = value
            self.register['sources'] = [v for i, v in enumerate(items) if i not in missing]
            _, counts = self.run_audit()
            self.assertIn(f"| {description} | {counts.get('bounded_pair', 0)} | "
                          f"{counts['bounded_windows']} |", body)

    def test_split_conflicts_are_still_withheld(self):
        copy = deepcopy(self.segment)
        copy.update(recording='another', split='development')
        self.segment['split'] = 'evaluation'
        self.data['segments'].append(copy)
        report = source_audit(self.data, self.register)
        self.assertIsNone(report['screened']['by_split'])
        self.assertEqual(report['screened']['manifest']['counts']['windows'], 6)
        self.assertEqual(report['shared_clock_segments']['exposure/first_receipt'], 2)

    def test_invalid_register_fails_closed(self):
        for value in ([], ['one', 'one'], 'clock', [' bad']):
            with self.assertRaises(ValueError):
                index_sources(dict(self.register, sources=[dict(self.sources[0], clock_groups=value)]))
        self.sources.append(self.sources[0])
        with self.assertRaises(ValueError):
            index_sources(self.register)
        with self.assertRaises(ValueError):
            source_audit(dict(self.data, version=1), self.register)

    def test_private_cli(self):
        def run(path, expected):
            output = StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                self.assertEqual(main([str(MANIFEST), str(path)]), expected)
            for value in ('private-key', 'synthetic-', 'test-camera', 'position-source', str(path)):
                self.assertNotIn(value, output.getvalue())
        run(REGISTER, 0)
        with TemporaryDirectory() as work:
            path = Path(work)/'private-key.json'
            self.sources[2]['record'] = 'private-key'
            path.write_text(json.dumps(self.register), encoding='utf8')
            run(path, 2)
            path.write_text('{"private-key":1,"private-key":2}', encoding='utf8')
            run(path, 1)
