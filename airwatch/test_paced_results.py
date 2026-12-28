import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .paced_dispatch import VIEWS,order
from .paced_results import DDL,ingest,labels,frame_rows
from .queue_deadlines import POLICIES,Q
from .reserve_protocol import digest,identifier


class PacedResultTests(unittest.TestCase):
    def test_keeps_missing_jobs(self):
        record=dict(mode='latest',arrivals=[0,1],samples=[dict(slot=0,dispatch_s=.01,
                    decoded_s=.02,completion_s=.03,available=True)])
        self.assertEqual([r[-1] for r in frame_rows(record)],['processed','replaced'])

    def test_temporary_label_cannot_bridge_missing_position(self):
        xyz=np.ones((len(Q),2,3))
        xyz[2]=np.nan
        votes=np.full(len(Q),None,object)
        votes[0]='DA62'
        held=list(labels((xyz,None,votes)))
        self.assertEqual(held[1][:2],(None,'DA62'))
        self.assertIsNone(held[3][1])

    def test_no_target_all_denominators_remain(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(DDL)
        plan=next(order())
        shot,sky=VIEWS[plan[1]]
        manifest=dict(inputs=['source']*4)
        meta=dict(height=720,cx=639.5,cy=639.5,fov=7.,k=[0]*4,
                  forward=[0,1,0],right=[1,0,0],up=[0,0,1])
        data=dict(arrivals=[0],mode=plan[3],summary=dict(shot=shot,sky=sky,edge=1280,
            profile='Guarded 811',mode='registered',group=True),
            cameras={f'cam{i}':dict(meta,enu=[i*250.,0.,10.]) for i in (0,1)},
            samples=[dict(slot=0,views=[[],[]],group=[],available=True,dispatch_s=.001,
                 decoded_s=.01,completion_s=.04,seconds=[0.,0.,0.,0.,.03])])
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=root/'run01'
            run.mkdir()
            path=run/'motion.json'
            path.write_text(json.dumps(data))
            info=dict(protocol=identifier(manifest),number=1,start_utc='time',trace=digest(path))
            (run/'complete.json').write_text(json.dumps(info))
            ingest(db,root,1,plan,manifest,{})
            self.assertEqual(db.execute("SELECT count(*) FROM queries WHERE reason='unprocessed'").fetchone()[0],
                             len(POLICIES)*131)
            self.assertEqual(db.execute("SELECT count(*) FROM comparisons WHERE control='missing'").fetchone()[0],
                             len(POLICIES)*256)
            path.write_text('{}')
            with self.assertRaises(ValueError):
                ingest(db,root,1,plan,manifest,{})
