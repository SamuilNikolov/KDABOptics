from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .check_archive import verify,verify_files,counts,verify_paced,rows,METRICS


class ArchiveTests(unittest.TestCase):
    def test_paced_deadlines(self):
        runs = rows(METRICS/'uhd_serial_811/paced.csv')
        with self.assertRaisesRegex(ValueError,'run order'):
            verify_paced(runs[:-1])
        for updates in [dict(late=-1),dict(on_time_correct=0),dict(on_time_correct=408),
                        dict(stale=0),dict(late=539)]:
            with self.subTest(updates=updates),self.assertRaisesRegex(ValueError,'paced UHD'):
                verify_paced([dict(runs[0],**updates),*runs[1:]])

    def test_published_results(self):
        n,report = verify()
        self.assertEqual(n,78)
        self.assertEqual(report,{'target':(10166,73,285,157),'secondary':(1153,393,1051,1844)})

    def test_windows_checkout_and_changed_values(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            expected = sha256(b'a\n1\n').hexdigest()
            (root/'manifest.json').write_text(json.dumps({'lf_tables':{'a.csv':expected}}))
            (root/'a.csv').write_bytes(b'a\r\n1\r\n')
            self.assertEqual(verify_files(root),1)
            (root/'a.csv').write_bytes(b'a\n2\n')
            with self.assertRaisesRegex(ValueError,'changed table'):
                verify_files(root)

    def test_missing_and_negative_counts(self):
        for row in (dict(projected=5,correct=2,wrong=0,abstained=1,missed=1),
                    dict(projected=3,correct=2,wrong=-1,abstained=1,missed=1)):
            with self.assertRaisesRegex(ValueError,'opportunity counts'):
                counts(row)
