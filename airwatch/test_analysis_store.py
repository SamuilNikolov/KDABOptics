import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .analysis_export import states
from .analysis_field import METHODS,summarize
from .analysis_store import add_field,create,insert,SCHEMA
from .check_analysis import check
from .moving_audit import Q


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.directory=TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path=Path(self.directory.name)/'runs.sqlite'
        self.csv=self.path.with_suffix('.csv')
        self.channels=[('type',self.csv,'frame','time',{'kind':'label','score':'score'})]

    def test_preserve_absence_and_frame_index(self):
        self.csv.write_text('frame,time,kind,score\n0,0.0,,0\n2,0.201,A,0.1\n')
        with create(self.path,{'model':'unit'}) as db:
            add_field(db,'A',[0.,.1,.201],self.channels)
        db=sqlite3.connect(self.path)
        try:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],SCHEMA)
            self.assertEqual(db.execute('SELECT count(*) FROM field_frames').fetchone()[0],3)
            recorded=db.execute('SELECT frame,values_json FROM field_measurements ORDER BY frame').fetchall()
            self.assertEqual([r[0] for r in recorded],[0,2])
            self.assertEqual(json.loads(recorded[0][1]),{'kind':None,'score':0.})
        finally:
            db.close()
        with self.assertRaises(FileExistsError),create(self.path,{}):
            pass

    def test_mismatched_input_never_published(self):
        for body in ['0,.10,A,1','3,.30,B,1','1,.10,A,1\n1,.10,B,2','1,.10,A,inf']:
            self.csv.write_text('frame,time,kind,score\n'+body+'\n')
            with self.assertRaises((ValueError,sqlite3.IntegrityError)),create(self.path,{}) as db:
                add_field(db,'a',[0.,.1],self.channels)
            self.assertFalse(self.path.exists())

    def test_missing_captures_and_failed_foreign_keys(self):
        with self.assertRaises(ValueError),create(self.path,{}) as db:
            insert(db,'takes',[(1,'registered','test','a','sky','unit',1280,12,'hash','{}','{}','x')])
        self.assertFalse(self.path.exists())
        with self.assertRaises(sqlite3.IntegrityError),create(self.path,{}) as db:
            insert(db,'outcomes',[(1,0,'paired','none',0,None,None,'missing')])
        self.assertFalse(self.path.exists())

    def test_signed_residuals(self):
        state=np.zeros((len(Q),2,3))
        state[0]=np.nan
        state[1,0]=[3.,-4.,-6.]
        state[1,1,0]=-7.
        bad=np.zeros(len(Q),bool)
        bad[2]=True
        rows=list(states(1,(state,bad,[None]*len(Q)),lambda q:np.zeros((len(q),3)),
                         np.array([1.,0.,0.])))
        self.assertEqual([row[3] for row in rows[:3]],['missing','supported','unsupported'])
        self.assertEqual(rows[0][-4:],(None,None,None,None))
        self.assertEqual(rows[1][-4:],(3.,5.,-6.,-7.))

    def test_family_denominators(self):
        records=[dict.fromkeys(METHODS,v) for v in ['A','B','other',None]]
        records[1][METHODS[1]]='A'
        r=list(summarize(records,'A'))
        self.assertEqual((r[0]['correct'],r[0]['wrong'],r[0]['other'],r[0]['withheld']),(1,2,1,1))
        self.assertEqual((r[1]['shared_calls'],r[1]['improved'],r[1]['lost']),(3,1,0))

    def test_public_groups(self):
        self.assertEqual(check(),158)
