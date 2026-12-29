import csv
from pathlib import Path
import unittest

from .proposal_limits import follow


def sample(i,point,score=.4):
    return dict(frame=i,t_s=i*.12,spacing_px=40.,x1=point,x2=point+40,
                y1=1,y2=1,intensity=score,edges=score,reason='observed')


class ProposalLimitTests(unittest.TestCase):
    def test_gap_breaks_streak(self):
        rows=[sample(0,0),sample(1,10),sample(2,10,None),sample(3,9),
              sample(4,9),sample(6,9),sample(7,21)]
        self.assertEqual([r[-1] for r in follow(rows,'edges',2)],[1,0,0,1,0,0])
        self.assertEqual([r[-1] for r in follow(rows,'edges',1)],[1,0,1,1,1,1])

    def test_review_is_not_an_input(self):
        data=[sample(i,i) for i in range(4)]
        expected=list(follow(data,'either',3))
        for row in data:
            row['review']='wrong'
        self.assertEqual(expected,list(follow(data,'either',3)))
        self.assertEqual([r[-1] for r in expected],[0,1,1])

    def test_ceiling_and_frozen_controls(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'proposal_limits.csv').open() as f:
            rows={(r['source'],r['policy'],r['window']):r for r in csv.DictReader(f)}
        with (root/'context_order.csv').open() as f:
            old={(r['source'],r['method']):r for r in csv.DictReader(f) if float(r['duration_s'])==0.}
        self.assertEqual(len(rows),84)
        for (s,p,w),r in rows.items():
            def n(k):
                return int(r[k])
            self.assertEqual(n('scheduled'),sum(map(n,('correct_possible','wrong_proposed',
                                                       'uncertain_proposed','no_candidate'))))
            self.assertEqual(n('correct_possible'),n('correct')+n('correct_withheld'))
            self.assertEqual(bool(r['tail_s']),bool(n('correct')))
            if n('correct'):
                self.assertGreaterEqual(float(r['tail_s']),float(r['best_tail_s']))
            if w!='all':
                continue
            for k in ('scheduled','correct','wrong','uncertain','correct_possible'):
                self.assertEqual(n(k),sum(int(rows[s,p,t][k]) for t in ('first10','later')))
            if p.startswith('after_'):
                self.assertEqual(n('correct'),int(old[s,p]['both']))
                for k in ('wrong','uncertain'):
                    self.assertEqual(n(k),int(old[s,p][k]))
