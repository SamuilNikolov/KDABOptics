import csv
from pathlib import Path
import unittest

import numpy as np

from .pair_context import compare,CONTEXT,policies,rectify,SOURCES


class ContextTests(unittest.TestCase):
    def test_translation_and_change_of_scale(self):
        y,x=np.mgrid[:500,:600]
        def image(k,left,top):
            return np.cos((x-left)/k/9.)+np.sin((y-top)/k/4.)
        a=rectify(image(1,110,85).astype('float32'),(110,85,174,85))
        b=rectify(image(2,180,245).astype('float32'),(180,245,308,245))
        frac,c,g=compare(a,b)
        self.assertEqual(frac,1.)
        self.assertGreater(min(c,g),.9999)

    def test_engine_interiors_and_flat_context(self):
        img=np.random.default_rng(440).integers(0,255,size=CONTEXT.shape,dtype=np.uint8)
        changed=img.copy()
        changed[~CONTEXT]=0
        ok=np.ones_like(CONTEXT)
        self.assertTrue(np.allclose(compare((img,ok),(changed,ok)),(1,1,1)))
        flat=np.zeros_like(img)
        self.assertEqual(compare((img,ok),(flat,ok)),(1.,None,None))
        self.assertEqual(compare((img,ok),(img,~ok)),(0.,None,None))

    def test_screen_is_prefix_invariant(self):
        def row(i):
            return (i,i*.1,10.,10.,74.,10.,.84,16,'observed',64.)
        a=[row(i) for i in range(6)]
        features={i:(.92,.5,None if i==2 else .39) for i in range(1,6)}
        result=dict(policies(a,features))
        for name,partial in policies(a[:4],features):
            self.assertEqual(result[name][:4],partial)
            self.assertEqual(partial[0][-1],1)
        self.assertEqual(result['edges40'][2][-2],'no_context')
        self.assertEqual(result['edges40'][1][-2],'appearance')
        self.assertEqual(result['intensity40'],result['restart_only'])

    def test_totals(self):
        with (Path(__file__).resolve().parents[1]/'docs/metrics/pair_context.csv').open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len({(r['source'],r['policy']) for r in rows}),22)
        for source in SOURCES:
            base=next(r for r in rows if r['source']==source and r['policy']=='restart_only')
            for row in (r for r in rows if r['source']==source):
                def total(fields):
                    return sum(int(row[k]) for k in fields.split())
                self.assertEqual(total('issued'),total('both wrong uncertain'))
                self.assertEqual(total('scheduled'),total('issued weak absent ambiguous pending scale_rejected '
                                                          'weak_score jump no_context appearance'))
                for k in ('both','wrong','uncertain'):
                    self.assertEqual(total(k),int(base[k])+total('new_'+k)-total('lost_'+k))
                self.assertGreaterEqual(float(row['longest_gap_s']),float(row['tail_gap_s']))
