"""Fail closed when age evidence is absent and challenge suspect timestamps."""
import csv
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from .absolute_clock import COLUMNS,bounds,evaluate,main


class TimeTests(unittest.TestCase):
    def test_bound(self):
        b=bounds([-.1,0.],.02,[.0,.79],.05,True,max_age_s=.8,reject_zero=False)
        np.testing.assert_allclose(b.low,[-.12,.72])
        np.testing.assert_allclose(b.high,[-.03,.82])
        self.assertTrue(b.measured.all())
        self.assertFalse(b.conflict)

    def test_one_bad_tag_taints_only_its_clock(self):
        age=[[.2,.91],[.3,.4]]
        b=bounds(.1,.01,age,.05,True,max_age_s=.8,trust_ceiling=True)
        np.testing.assert_array_equal(b.conflict,[True,False])
        np.testing.assert_array_equal(b.measured,[[False,False],[True,True]])
        np.testing.assert_allclose(b.low,[[.09,.09],[.34,.44]])
        np.testing.assert_allclose(b.high,[[.91,.91],[.46,.56]])
        strict=bounds(.1,.01,age,.05,True,max_age_s=.8)
        np.testing.assert_array_equal(strict.available,[[False,False],[True,True]])
        c=bounds(.1,.01,age,.05,[True,False],max_age_s=.8)
        self.assertFalse(c.conflict.any())
        self.assertTrue(c.measured[:,0].all())
        self.assertFalse(c.available[:,1].any())

    def test_missing_no_cap(self):
        b=bounds(.1,.01,[.3,np.nan,.5],.05,True)
        np.testing.assert_array_equal(b.available,[True,False,True])
        self.assertTrue(np.isnan(b.high[1]))
        c=bounds(.1,.01,[.3,-.2,.5],.05,True)
        self.assertTrue(c.conflict)
        self.assertFalse(c.available.any())

    def test_offset_and_zero(self):
        b=bounds(.1,.01,[.1,.4,.93],.05,True,max_age_s=.8,offset_s=.1,reject_zero=True)
        self.assertFalse(b.conflict)
        np.testing.assert_array_equal(b.measured,[False,True,True])
        np.testing.assert_allclose(b.low,[.09,.34,.87])
        np.testing.assert_allclose(b.high,[.91,.66,.91])

    def test_invalid(self):
        for kwargs in (dict(frame=np.nan),dict(frame_error=-.1),dict(age=[np.inf]),
                       dict(age_error=-1.),dict(offset_s=-1.),dict(max_age_s=np.inf),
                       dict(max_age_s=-1.)):
            with self.assertRaises(ValueError):
                bounds(**dict(dict(frame=0.,frame_error=.1,age=[.5],age_error=.1,received=True),**kwargs))

    def rows(self):
        return [dict(zip(COLUMNS,(str(i),t,-42.,70.,0.,.02,'position_epoch',.6,.05)))
                for i,t in enumerate([2.,3.,4.,10.,11.,12.])]

    def test_receipt_and_missing(self):
        rows=self.rows()
        self.assertEqual(evaluate(rows)['late']['decision'],'inside')
        for source in ('receipt','unknown','missing'):
            replaced=[dict(r,age_source=source,age_s='0') for r in rows]
            r=evaluate(replaced)
            self.assertEqual(r['unavailable'],6)
            self.assertEqual(r['late']['decision'],'missing')
            r=evaluate(replaced,max_age_s=.8)
            self.assertEqual(r['fallback'],6)
            self.assertEqual(r['late']['decision'],'unresolved')
        for change in (dict(age_source='other'),dict(age_s='nan'),dict(age_error_s='-1'),
                       dict(frame_error_s='inf'),dict(sample='0')):
            with self.assertRaises(ValueError):
                evaluate(rows[:-1]+[dict(rows[-1],**change)])

    def test_cli_zero_reset(self):
        rows=[dict(r,age_s=0.) for r in self.rows()]
        self.assertEqual(evaluate(rows,max_age_s=.8,reject_zero=False)['late']['decision'],'behind')
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/'case.csv'
            with file.open('w',newline='') as f:
                writer=csv.DictWriter(f,COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            args=['absolute_clock',str(file),'--max-age-s','.8']
            out=StringIO()
            with patch('sys.argv',args),redirect_stdout(out):
                main()
        data=json.loads(out.getvalue())
        self.assertEqual(data['sustained']['decision'],'unresolved')
        self.assertEqual(data['fallback'],6)
        self.assertFalse(data['conflict'])

    def test_public_counts(self):
        from .check_absolute_clock import check
        self.assertEqual(check(),252)


if __name__=='__main__':
    unittest.main()
