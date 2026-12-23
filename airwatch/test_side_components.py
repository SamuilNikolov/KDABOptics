from math import degrees,atan2
from unittest import TestCase
from unittest.mock import patch

from . import side_components as study


class SideComponentTests(TestCase):
    def test_directions(self):
        for sign in (1,-1):
            length,angle,error = study.components(25,sign,sign*22.,-4.)
            self.assertEqual(length,22.)
            self.assertAlmostEqual(angle,degrees(atan2(4.,22.)))
            self.assertEqual(error,5.)
        for a,b in ((0,0),(-15,1),(float('inf'),1),(15,float('nan'))):
            with self.assertRaises(ValueError):
                study.components(25,1,a,b)

    def fixture(self):
        vectors = [(19,0),(31,-6),(22,4),(21,4),(25,7)]
        jobs = [dict(clip='WX_Heavy_landing_DA42',profile='nominal',seed=i) for i in range(5)]
        records = [dict(job=i,size=25,association='ordinary',grade=4 if i==2 else 3,
                        right=x*(-1)**i,up=y) for i,(x,y) in enumerate(vectors)]
        ref = [dict(scope=k,profile='nominal',method='gate',case='side25',association='ordinary',
                    stations=5,raw=5,signed=5,prompt=5,accurate=1)
               for k in ('all','WX_Heavy','landing','DA42')]
        return jobs,records,ref

    def small(self,jobs,data,ref):
        with patch.object(study,'schedule',return_value=jobs),patch.object(study,'SIZES',(25,)), \
                patch.object(study.base,'ASSOCIATIONS',('ordinary',)):
            return list(study.aggregate(data,{},ref))

    def test_overlap_and_diagonal(self):
        group = self.small(*self.fixture())
        r, = [v for v in group if v['scope']=='WX_Heavy_diamonds']
        self.assertEqual([r[k] for k in ('under','over','vertical','both','combined')],[1,1,2,1,1])
        self.assertEqual(r['along_m_p50'],22.)
        self.assertEqual(r['accurate'],1)
        self.assertEqual(r['angle15'],4)

    def test_reconcile_rejects_corruption(self):
        jobs,items,ref = self.fixture()
        for rows in (items[:-1],items+items[:1],[dict(r,grade=4) for r in items]):
            with self.assertRaises(ValueError):
                self.small(jobs,rows,ref)
        with self.assertRaises(ValueError):
            self.small(jobs,items,ref[:-1])

    def test_complete_archive(self):
        self.assertEqual(study.audit(),13824)
