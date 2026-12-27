import unittest

from .coherence_check import check_counts,index,verify


class AggregateTests(unittest.TestCase):
    def test_categories(self):
        clean = dict(released=10,abstained=20,absent=2,retained=8,paired=5,within5=4)
        check_counts(clean,32)
        for bad in (dict(absent=0),dict(within5=6),dict(paired=9),dict(retained=11),
                    dict(abstained=-1,absent=23),dict(within5=-1)):
            with self.assertRaises(ValueError):
                check_counts(dict(clean,**bad),32)

    def test_missing_and_duplicate(self):
        row = dict(method='fusion',count=9)
        with self.assertRaises(ValueError):
            index([row,row],('method',))
        with self.assertRaises(ValueError):
            verify([],[])
