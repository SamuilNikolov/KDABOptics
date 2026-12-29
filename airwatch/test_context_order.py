import csv
from pathlib import Path
import unittest

from .context_order import decide,grid,mask,METHODS


def candidate(i,t):
    return (i,t,0,0,64,0,.9,16,'observed',64.)


class OrderTests(unittest.TestCase):
    def test_history_recovery(self):
        # A new run needs three adjacent candidates. The first one's surroundings fail.
        seq=[candidate(i,t) for i,t in enumerate([0.,2.,2.1,2.2,2.3])]
        features={1:(None,.4),2:(.5,.4),3:(.45,.4),4:(.5,.4)}
        path={(i,m):r for i,m,*r in decide(seq,features)}
        self.assertEqual(path[3,'before_intensity'][1],0)
        self.assertEqual(path[3,'after_intensity'],['restarted',1,'restarted'])
        self.assertEqual(path[3,'before_edges'],['restarted',1,'restarted'])
        self.assertEqual(path[4,'before_intensity'],['restarted',1,'restarted'])
        self.assertEqual(len(path),len(METHODS)*4)

    def test_failure_can_stay_internal(self):
        rows=[candidate(i,i/10) for i in range(3)]
        scores={1:(.39,None),2:(1.,.4)}
        stream={(i,m):r for i,m,*r in decide(rows,scores)}
        self.assertEqual(stream[1,'after_intensity'],['accepted',0,'appearance'])
        self.assertEqual(stream[1,'after_edges'],['accepted',0,'no_context'])
        self.assertEqual(stream[2,'after_edges'],['accepted',1,'accepted'])

    def test_half_open_outages(self):
        rows=[candidate(i,t) for i,t in enumerate([.2,1.2,1.7,2.7])]
        self.assertEqual(list(grid(rows)),[(0,.2,0.),(1,1.2,.5),(2,2.2,.5),(1,1.2,1.5)])
        self.assertEqual([r[-2] for r in mask(rows,1.2,.5)],['observed','outage','observed','observed'])
        self.assertEqual(list(mask(rows,.2,0)),rows)

    def test_release_conservation(self):
        with (Path(__file__).resolve().parents[1]/'docs/metrics/context_order.csv').open() as f:
            data={(r['source'],r['duration_s'],r['method']):r for r in csv.DictReader(f)}
        self.assertEqual(len(data),30)
        for (s,d,m),r in data.items():
            ctrl=data[s,d,'original']
            self.assertEqual(r['scheduled'],ctrl['scheduled'])
            for key in ('both','wrong','uncertain'):
                self.assertEqual(int(r[key]),int(ctrl[key])+int(r['gained_'+key])-int(r['lost_'+key]))
                if m.startswith('after_'):
                    self.assertEqual(int(r['gained_'+key]),0)
                    first=data[s,d,m.replace('after_','before_')]
                    self.assertEqual(int(r[key])-int(first[key]),
                                     int(r['only_after_'+key])-int(r['only_before_'+key]))
