"""Integration checks with public, artificial records. No field observations."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from math import atan, ceil, cos, floor, hypot, sin
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import rooftop_paired as pilot, rooftop_reference as reference
from . import test_rooftop_warning as rehearsal


FILE = rehearsal.EXAMPLES/'synthetic_rooftop_reference.json'


class Review(unittest.TestCase):
    def setUp(self):
        self.case = rehearsal.FirstWarning()
        self.case.setUp()
        self.document = pilot.load(FILE)
        self.record = self.document['entries'][0]
        self.slots = self.record['slots']

    def compare(self, document):
        c = self.case
        return pilot.compare(c.manifest, c.sources, c.outcomes, landmarks=c.survey, references=document)

    def review(self):
        result = self.compare(self.document)
        accuracy = result['paired']['development'].pop('reference_accuracy')
        for split, other in result['paired'].items():
            if split != 'development':
                self.assertIn('reference_accuracy', other)
                del other['reference_accuracy']
        self.assertEqual(result, self.compare(None))
        return accuracy

    def test_constructed_intervals_and_denominators(self):
        original = deepcopy(self.document)
        result = self.review()
        self.assertEqual(self.document, original)
        anchors = self.case.row['anchors_px']
        measured = dict(zip(self.case.row['track_frames'], anchors, strict=True))
        # Independent calculation. 5000 m north of this camera, each pixel spans 5/8 m east.
        for arm, slots, expected in (('control', (0, 1, 2, 4, 5), 'outside'),
                                     ('forward', (0, 1, 2), 'within')):
            angles, contributions = [], []
            for i in slots:
                u, _ = measured[self.case.frames[i]]
                east, north = self.slots[i]['en_m']
                t = sum(self.slots[i]['epoch_us'])/2e6
                self.assertEqual((east, north), (273.5+25*t, 5020))
                a = atan((u-960)/8000)
                angles.append(a)
                contributions.append((10+(u-960)*5/8-east)*cos(a))
            length = hypot(sum(map(sin, angles)), sum(map(cos, angles)))
            lo, hi = [(sum(contributions)+d*len(slots))/length for d in (-1, 1)]
            self.assertTrue(lo > 5 if arm == 'control' else -5 < lo < hi < 5)
            printed = (rehearsal.EXAMPLES.parent/'ROOFTOP_DISTANCE.md').read_text(encoding='utf8')
            display = f'[{floor(1000*lo)/1000:.3f}, {ceil(1000*hi)/1000:.3f}]'.replace('-', '−')
            self.assertIn(display, printed)
            self.assertEqual(result[arm]['counts'][expected], 1)
            ranking = result[arm]['closer_than_zero']
            winner = 'zero' if arm == 'control' else 'measured'
            self.assertEqual(ranking['counts'][winner], 1)
            n = int(expected == 'within')
            for key in ('per_entry', 'per_warning', 'per_estimate', 'per_complete_reference'):
                self.assertEqual(result[arm][key], dict(lower_count=n, upper_count=n, denominator=1))
                self.assertEqual(ranking[key], result[arm][key])
                self.assertEqual(result[arm]['within_and_closer'][key], result[arm][key])
        self.assertIsNone(result['right']['per_warning'])
        self.assertIsNone(result['right']['closer_than_zero']['per_estimate'])
        self.assertIsNone(result['right']['within_and_closer']['per_warning'])
        self.assertEqual(result['right']['per_entry'], dict(lower_count=0, upper_count=0, denominator=1))

    def test_changes_cannot_affect_warnings_or_estimates(self):
        for slot in self.slots:
            if slot is not None:
                slot['en_m'][0] += 20
        self.assertEqual(self.review()['forward']['counts']['outside'], 1)
        self.slots[2]['radius_m'] = 100
        for arm in ('control', 'forward'):
            result = self.review()[arm]
            self.assertEqual(result['counts']['boundary_with_radius'], 1)
            self.assertEqual(result['closer_than_zero']['counts']['unresolved_with_radius'], 1)
            self.assertEqual(result['per_estimate'], dict(lower_count=0, upper_count=1, denominator=1))

    def test_missing_positions_keep_the_original_prefix(self):
        self.slots[11] = None
        self.assertEqual(self.review()['control']['counts']['outside'], 1)
        self.slots[5] = None
        result = self.review()
        self.assertEqual(result['control']['counts']['missing_reference'], 1)
        self.assertEqual(result['forward']['counts']['within'], 1)
        self.slots[0] = None
        missing = self.review()
        self.document['entries'] = []
        self.assertEqual(missing, self.review())
        for arm in ('control', 'forward'):
            self.assertEqual(missing[arm]['per_entry'], dict(lower_count=0, upper_count=1, denominator=1))
            self.assertIsNone(missing[arm]['per_complete_reference'])
            ranking = missing[arm]['closer_than_zero']
            self.assertEqual(ranking['counts']['missing_reference'], 1)
            self.assertIsNone(ranking['per_complete_reference'])
            self.assertEqual(missing[arm]['within_and_closer']['per_entry'], missing[arm]['per_entry'])

    def test_earlier_singleton_and_right_turn(self):
        for p in self.case.pos[1:3]:
            p['course_en'] = None
        self.case.rescore()
        self.slots[0] = None
        self.assertEqual(self.review()['forward']['counts']['missing_reference'], 1)
        self.case.pos[0]['course_en'] = None
        self.case.rescore()
        self.assertEqual(self.review()['forward']['counts']['missing_reference'], 0)
        for p in self.case.pos[:3]:
            p['course_en'] = [0, 1]
        self.case.rescore()
        self.assertEqual(self.review()['right']['counts']['missing_reference'], 1)

    def test_declarations_and_join_keys(self):
        for field in reference.DECLARATIONS:
            for value in (False, 1, None):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.compare(dict(version=1, entries=[dict(self.record, **{field: value})]))
        for changes in (dict(entry_us=1), dict(entry_us=False), dict(recording='another'),
                        dict(flight='other'), dict(aircraft='other'), dict(source=''), dict(aircraft_point=' '),
                        dict(slots=self.slots[:-1]), dict(unknown=1)):
            with self.subTest(change=list(changes)), self.assertRaises(ValueError):
                self.compare(dict(version=1, entries=[dict(self.record, **changes)]))
        for doc in (dict(version=True, entries=[]), dict(version=1, entries=[self.record]*2),
                    dict(version=1, entries=[None]), dict(version=1, entries={}, extra=True)):
            with self.assertRaises(ValueError):
                self.compare(doc)

    def test_wrong_report_or_epoch_fails_even_after_all_warnings(self):
        for changes in (dict(key='pos11'), dict(epoch_us=[13800000]*2), dict(epoch_us=[13500000]*2),
                        dict(epoch_us=[13510000, 13490000]), dict(epoch_us=[13490001, 13510000]),
                        dict(en_m=[1]), dict(en_m=[False, 0]), dict(radius_m=-1),
                        dict(radius_m=True), dict(radius_m=float('nan'))):
            slots = self.slots[:-1]+[dict(self.slots[-1], **changes)]
            with self.subTest(change=changes), self.assertRaises(ValueError):
                self.compare(dict(version=1, entries=[dict(self.record, slots=slots)]))
        self.slots[3] = dict(self.slots[2], key='pos4', epoch_us=[5490000, 5510000])
        with self.assertRaises(ValueError):
            self.compare(self.document)

    def test_no_bypass_of_survey_identity_or_timing(self):
        c = self.case
        with self.assertRaises(ValueError):
            pilot.compare(c.manifest, c.sources, c.outcomes, references=self.document)
        c.encounter['aircraft'] = None
        with self.assertRaises(ValueError):
            self.compare(self.document)
        missing = self.compare(dict(version=1, entries=[]))['paired']['development']
        self.assertEqual(missing['reference_accuracy']['control']['counts']['missing_reference'], 1)
        c.encounter['aircraft'] = 'test-aircraft'
        c.encounter['link'] = 'ambiguous'
        c.pos[:] = [None]*12
        c.rescore()
        with self.assertRaises(ValueError):
            self.compare(self.document)
        self.document['entries'] = []
        self.assertIsNone(self.review()['forward']['per_warning'])
        c.encounter['link'] = 'independent'
        c.sources['sources'][1]['independent_of_target_fit'] = False
        self.assertIsNone(self.review()['control']['per_estimate'])

    def test_conflicted_splits_do_not_open_reference_file(self):
        c = self.case
        c.manifest['segments'].append(dict(deepcopy(c.segment), recording='other', split='evaluation'))
        c.outcomes['entries'].append(dict(deepcopy(c.row), recording='other'))
        c.survey['recordings']['other'] = deepcopy(c.survey['recordings']['test-camera'])
        c.outcomes['cameras']['other'] = deepcopy(c.outcomes['cameras']['test-camera'])
        with patch.object(pilot, 'load', side_effect=AssertionError):
            self.assertIsNone(self.compare(FILE)['paired'])

    def test_separate_recordings_and_flights_cannot_borrow_references(self):
        c = self.case
        segment, row = deepcopy(c.segment), deepcopy(c.row)
        segment.update(recording='other', split='evaluation', session='separate')
        segment['encounters'][0].update(flight='another', aircraft='separate-aircraft')
        row.update(recording='other', flight='another')
        c.manifest['segments'].append(segment)
        c.outcomes['entries'].insert(0, row)
        c.survey['recordings']['other'] = deepcopy(c.survey['recordings']['test-camera'])
        c.outcomes['cameras']['other'] = deepcopy(c.outcomes['cameras']['test-camera'])
        result = self.compare(self.document)['paired']
        self.assertEqual(result['evaluation']['reference_accuracy']['forward']['counts']['missing_reference'], 1)
        self.assertEqual(result['development']['reference_accuracy']['forward']['counts']['within'], 1)

    def test_cli_opens_last_and_returns_only_counts(self):
        argv = [*map(str, rehearsal.FILES[:3]), '--landmarks', str(rehearsal.FILES[3]), '--references']
        events = []
        original, summarize = pilot.load, pilot.rooftop_first_sign.summarize

        def observe_load(path):
            if path == FILE:
                events.append('opened')
            return original(path)

        def observe_summary(rows):
            events.append('scored')
            return summarize(rows)

        output = StringIO()
        with redirect_stdout(output), patch.object(pilot, 'load', side_effect=observe_load), \
                patch.object(pilot.rooftop_first_sign, 'summarize', side_effect=observe_summary):
            self.assertEqual(pilot.main([*argv, str(FILE)]), 0)
        result = json.loads(output.getvalue())['paired']
        self.assertEqual(events, ['scored']*len(result)+['opened'])
        self.assertEqual(result['development']['reference_accuracy'], self.review())
        for item in ('flight', 'recording', 'aircraft', 'aircraft_point', 'source'):
            self.assertNotIn(self.record[item], output.getvalue())
        for item in ('pos1', '13490000', '5020', 'radius_m', 'epoch_us', 'en_m'):
            self.assertNotIn(item, output.getvalue())
        with TemporaryDirectory() as work:
            path = Path(work)/'private-source.json'
            for malformed in ('null', '{"version":1,"entries":[],"entries":[]}', '{"private-reference":0}'):
                path.write_text(malformed, encoding='utf8')
                failure = StringIO()
                with redirect_stdout(failure):
                    self.assertEqual(pilot.main([*argv, str(path)]), 1)
                self.assertNotIn('private', failure.getvalue())
                self.assertNotIn(work, failure.getvalue())


if __name__ == '__main__':
    unittest.main()
