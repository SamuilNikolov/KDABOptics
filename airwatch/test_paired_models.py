"""Check pairing and restart behavior with small deterministic records."""
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .paired_models import process,verify
from .analysis_store import DDL
from .paired_store import PAIR_TABLES,audit


class Pairs(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source=Path(self.tmp.name)/'source'
        self.dest=Path(self.tmp.name)/'output'
        self.dest.mkdir()
        for side in ('0','1'):
            folder=self.source/side
            folder.mkdir(parents=True)
            (folder/'capture.json').write_text('{}')
            (folder/'frames.mjpg').write_bytes(b'same')
        (self.source/'complete').touch()
        self.calls=[]

    def simulate(self,base,mode,profile,stop):
        self.calls.append(profile)
        return dict(cameras={'f':2000},samples=[dict(slot=k,available=k!=1) for k in range(3)],
                    summary=dict(shot='target',sky='cloud',mode=mode,edge=1280,
                                 profile='Guarded 811' if profile=='guarded' else 'Silhouette'))

    def run_pair(self,first='guarded',stop=lambda:False):
        with patch('airwatch.paired_models.simulate',self.simulate):
            return process(self.source,self.dest,first,dict(version=1),stop)

    def test_same_captures(self):
        self.assertEqual(self.run_pair(),'processed')
        self.assertEqual(self.run_pair(),'verified')
        self.assertEqual(self.calls,['guarded','bundled'])
        self.assertEqual(json.loads((self.dest/'source'/'pair.json').read_text())['order'],self.calls)
        with self.assertRaises(ValueError):
            self.run_pair('bundled')
        (self.source/'0'/'frames.mjpg').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_failed_second_pass(self):
        with self.assertRaises(InterruptedError):
            self.run_pair(stop=lambda:len(self.calls)>0)
        self.assertEqual(self.calls,['guarded'])
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_changed_output(self):
        self.run_pair()
        (self.dest/'source'/'guarded'/'motion.json').write_text('{}')
        with self.assertRaises(ValueError):
            self.run_pair()

    def test_incompatible_exposures(self):
        a=self.simulate(None,'registered','bundled',None)
        b=self.simulate(None,'registered','guarded',None)
        verify(a,b)
        b['samples'][1]['available']=True
        with self.assertRaises(ValueError):
            verify(a,b)
        b['samples']=a['samples']
        b['cameras']={}
        with self.assertRaises(ValueError):
            verify(a,b)

    def test_sql_never_joins_different_draws_or_shifts(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(DDL+PAIR_TABLES)
        for i,name in enumerate(('bundled','guarded'),1):
            db.execute("INSERT INTO takes VALUES (?,'registered','path','a','sky',?,1280,480,?,'{}','{}','0')",
                       (i,name,name))
            db.execute("INSERT INTO source_pairs VALUES (1,'images',?,?,?)",(i,name,i))
            db.execute("INSERT INTO states(take_id,tick,t_s,status) VALUES (?,0,1.5,'missing')",(i,))
            db.execute("INSERT INTO outcomes VALUES (?,0,'paired','full',40,25,45,'ahead')",(i,))
        db.execute("INSERT INTO outcomes VALUES (2,1,'paired','full',40,25,45,'ahead')")
        db.execute("INSERT INTO outcomes VALUES (2,0,'paired','step',40,25,45,'ahead')")
        db.execute("INSERT INTO outcomes VALUES (2,0,'paired','full',-40,-45,-25,'behind')")
        self.assertEqual(db.execute('SELECT count(*) FROM matched_states').fetchone(),(1,))
        self.assertEqual(db.execute('SELECT draw,onset,shift_m FROM matched_decisions').fetchall(),[(0,'full',40)])
        with self.assertRaises(ValueError):
            audit(db,1)
