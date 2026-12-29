"""Public aggregate checks without the private image or radio archives."""
import csv
from pathlib import Path
import unittest


def table(name):
    with (Path(__file__).resolve().parents[1]/'docs/metrics'/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


class EvidenceTableTests(unittest.TestCase):
    def test_admission(self):
        rows=table('admit')
        self.assertEqual(len(rows),432)
        refs={(r['block'],r['subset'],r['policy']):r for r in rows if r['hz']=='30'}
        for r in rows:
            ref=refs[r['block'],r['subset'],r['policy']]
            self.assertEqual(int(r['query_late50']),int(ref['query_late50'])+int(r['added50'])-int(r['saved50']))
            self.assertEqual(int(r['admitted'])+int(r['skipped']),int(r['exposures']))
            self.assertEqual(int(r['positions'])+int(r['lost_ticks'])-int(r['new_ticks']),int(ref['positions']))
            self.assertEqual(int(r['ticks']),int(r['query_count']))
            self.assertEqual(int(r['available']),int(r['paired'])+int(r['gained']))

    def test_rolling(self):
        rows=table('rolling')
        self.assertEqual(len(rows),564)
        for r in rows:
            for label in ('first','sustained'):
                cumulative=[int(r[label+'_by_'+str(j)]) for j in range(1,8)]
                self.assertEqual(sorted(cumulative),cumulative)
                self.assertEqual(cumulative[-1],int(r[label]))
            self.assertEqual(int(r['sustained_by_1']),0)
            self.assertLessEqual(int(r['sustained']),int(r['first']))
            self.assertEqual(int(r['trials']),int(r['sustained'])+int(r['censored']))
            self.assertEqual(int(r['trials']),sum(int(r[k]) for k in ('pre_correct','pre_unknown','pre_wrong')))
            self.assertLessEqual(int(r['shared_sustained']),int(r['shared_pre']))

    def test_epoch(self):
        rows=table('epoch_path')
        self.assertEqual(len(rows),72)
        baseline={(r['clock'],r['grouping'],r['condition']):r for r in rows if r['method']=='project'}
        for r in rows:
            self.assertEqual(r['paired'],baseline[r['clock'],r['grouping'],r['condition']]['paired'])
            self.assertEqual(int(r['used']),int(r['paired'])+int(r['exclusive']))
            self.assertEqual(int(r['scheduled']),sum(int(r[key]) for key in
                ('used','lost','no_recent_frame','no_fit','slow','outside','not_ready','gap','path_slow')))

    def test_images(self):
        points=table('cue_direction')
        self.assertEqual(len(points),329)
        for r in points:
            self.assertLessEqual(int(r['shared']),int(r['usable']))
            self.assertLessEqual(int(r['shared_ticks']),int(r['positions']))
            self.assertLessEqual(int(r['agree']),int(r['pairs']))
        front=table('rear_pairs')
        reference={(r['source'],r['cutoff']):r for r in front if r['method']=='combined'}
        after=table('rear_contrast')
        self.assertEqual((len(front),len(after)),(42,48))
        for r in front+after:
            self.assertEqual(int(r['visible']),sum(int(r[k]) for k in ('within10','outside10','withheld_visible')))
            if 'added10' in r:
                old=reference[r['source'],r['cutoff']]
                self.assertEqual(int(r['within10']),int(old['within10'])+int(r['added10'])-int(r['lost10']))
