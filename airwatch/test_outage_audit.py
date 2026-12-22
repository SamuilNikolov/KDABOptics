"""Small synthetic all-track checks independent of the Unreal recordings."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from .outage_audit import associations,crossed,replay,verify_reproduction,summarize


class OutageAudit(unittest.TestCase):
    def test_summary_separates_identity_and_label_errors(self):
        clip = dict(run='one',n=5,observations=8,actor='DA42',crossings=2,same=1,switch=0,
                    unresolved=1,identity_changes=1,target=5,target_calls=3,target_correct=3,
                    secondary=2,secondary_calls=1,secondary_correct=0,unexplained=1,
                    unexplained_calls=0,duplicate=0,duplicate_calls=0,edge=0,edge_calls=0)
        all_rows = summarize([clip,dict(clip,actor='DA62')])
        self.assertEqual(all_rows[0]['secondary_wrong'],2)
        self.assertEqual(all_rows[0]['target_abstained'],4)
        self.assertEqual(all_rows[0]['switch'],0)
        self.assertEqual(all_rows[1]['secondary_abstained'],1)
        for change in ({'same':0},{'observations':7}):
            with self.assertRaises(ValueError):
                summarize([dict(clip,**change)])

    def test_raw_crossings(self):
        def track(k,*times):
            return SimpleNamespace(ident=k,history=[(t,None) for t in times])
        tracks = [track(2,0.,.45),track(3,.1,.43),track(4,.24,.45),track(5,.45)]
        self.assertEqual(list(crossed(tracks,.45,{0.:0,.45:13})),
                         [dict(track=2,before=0,after=13,gap_ms=450.)])

    def test_matching_missing_and_switch(self):
        links = [dict(track=i,before=1,after=15) for i in (1,2,3)]
        def evidence(i,t,name):
            return dict(frame=t,track=i,reference=name,match='secondary',visual='DA62')
        details = [evidence(1,1,'C172P'),evidence(1,15,'C172P'),evidence(2,1,'DA42'),
                   evidence(2,15,'DA62'),evidence(3,15,'DA42')]
        rows = list(associations(links,details))
        self.assertEqual([r['identity'] for r in rows],['same','switch','unresolved'])
        self.assertEqual(rows[2]['before_match'],'absent')
        with self.assertRaises(ValueError):
            list(associations(links+links,details))
        with self.assertRaises(ValueError):
            list(associations(links,details+details))

    def test_exact_reproduction(self):
        old = dict(frame=1,scene_s=7.,status='processed',decision='abstained',
                   track=1,angle_deg=.032,prediction='')
        verify_reproduction([old],[dict(old,prediction=None)])
        for change in ({'frame':0},{'scene_s':7.1},{'status':'stale'},{'decision':'wrong'},
                       {'track':2},{'angle_deg':.0321},{'prediction':'C172P'}):
            with self.assertRaises(ValueError):
                verify_reproduction([old],[dict(old,**change)])
        with self.assertRaises(ValueError):
            verify_reproduction([old],[])

    @patch('airwatch.outage_audit.audit')
    @patch('airwatch.outage_audit.evaluation_labels')
    def test_only_processed_images_reach_vision(self,labels,audit):
        stamps = [0.,.11,.39,.46]
        rec = SimpleNamespace(scene=stamps,frames=lambda:enumerate(range(4)),crop=lambda x:x,
                              path='trial',lenses={0:SimpleNamespace(eye=np.zeros(3))})
        observed = []
        tr = SimpleNamespace(ident=8,history=[])
        def step(images,t):
            observed.append((images,t))
            self.assertFalse(labels.called)
            tr.history.append((t,None))
            return []
        engine = SimpleNamespace(step=step,tracker=SimpleNamespace(tracks=[tr]))
        labels.return_value = dict(visible=np.ones(4,bool),state=np.ones((4,6)))
        audit.return_value = ({},[])
        rows = [dict(frame=i,scene_s=t,status=status,
                     decision='missed' if status=='processed' else 'dropped')
                for i,(t,status) in enumerate(zip(stamps,['processed','injected','stale','processed']))]
        stats,links,_ = replay(engine,rec,rows)
        self.assertEqual(observed,[({0:0},0.),({0:3},.46)])
        self.assertEqual(stats['unresolved'],1)
        self.assertEqual(links[0]['gap_ms'],460.)
        self.assertEqual([r['frame'] for r in audit.call_args.args[1]],[0,3])
