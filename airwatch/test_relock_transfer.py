import sqlite3
import unittest
import numpy as np

from .check_anchor_comparison import ROOT,table
from .relock_inspect import catalog,outcomes
from .relock_transfer import DDL,LIMIT,locate,match


class TestTransfer(unittest.TestCase):
    def test_matching_parity(self):
        self.assertEqual(LIMIT,1.25)
        rng=np.random.default_rng(452)
        gray=rng.integers(0,256,(1080,1920),dtype=np.uint8)
        patches=[gray[530:564,x:x+34] for x in (814,926)]
        self.assertEqual(locate(gray,patches,match.CROP),match.locate(gray,patches))

    def test_deduplicate_only_identical_marks(self):
        db=sqlite3.connect(':memory:')
        try:
            db.executescript(DDL)
            for region in ('central','entire'):
                for i in (0,2,4):
                    x=1+int(i==4 and region=='central')
                    db.execute('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                            (region,i,i*.1,x,5,100,5,.7,28,'observed',100-x))
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                            (region,i,'natural','direct','accepted',1))
            items=catalog(db)
            self.assertEqual(len(items),3)
            marks=[dict(item=i,verdict='both') for i in (1,2,3)]
            self.assertEqual([r['both'] for r in outcomes(db,items,marks)],[2,2])
            with self.assertRaises(ValueError):
                list(outcomes(db,items,marks[:2]))
        finally:
            db.close()

    def test_complete_reviews(self):
        data=table(ROOT/'relock_transfer.csv',('region','scene','method'))
        self.assertEqual(len(data),16)
        for region in ('central','entire'):
            for scene in ('natural','masked'):
                direct=data[region,scene,'direct']
                for m in ('direct','timeout','restart','ratio125'):
                    r=data[region,scene,m]
                    self.assertEqual(r['scheduled'],387)
                    self.assertEqual(r['masked'],12 if scene=='masked' else 0)
                    self.assertEqual(r['emitted'],sum(r[k] for k in ('both','wrong','uncertain')))
                    for k in ('both','wrong','uncertain'):
                        self.assertLessEqual(r['start_'+k],r[k])
                        self.assertLessEqual(r[k],direct[k])
                    self.assertEqual(r['restarted'],sum(r['start_'+k] for k in ('both','wrong','uncertain')))
                    self.assertEqual(r['emitted']+r['pending']+r['lost_lock']+r['scale_rejected'],direct['emitted'])
                    self.assertEqual(sum(direct[k] for k in ('absent','weak','ambiguous','masked','emitted')),387)
