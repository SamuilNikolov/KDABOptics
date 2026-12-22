"""Exercise native comparisons without reading any recorded or held-out clip."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import native_pair_audit as audit
from .reserve_protocol import identifier,read,write_once,digest
from .reserve_run import commit
from .test_reserve_audit import fixture


def cases():
    for coat in audit.COATS:
        _,_,scene,frames = fixture()
        group = {}
        for edge,method in audit.ARMS:
            values = deepcopy(frames['baseline' if method=='rank' else 'analyzer'])
            if edge==1920:
                values[-1]['observations'][0].update(visual_model='DA42',model='DA42')
                if coat=='red':
                    values[0]['observations'].pop(0)
            group[edge,method] = deepcopy(scene),values
        yield ('DA42','landing',coat),group


def all_rows(results,section,role=None):
    return {(r['width'],r['method']):r for r in results[section]
            if r['actor']==r['coat']=='all' and r.get('role')==role}


class NativeAuditTests(unittest.TestCase):
    def test_intersection_and_absolute_coverage(self):
        data = list(cases())
        data[0][1][1920,'guarded'][0][2]['DA62']['visible'][1] = False
        data[0][1][1920,'rank'][0][2]['DA62']['visible'][1] = False
        output = audit.aggregate(data)
        rows = all_rows(output,'paired','target')
        a,b = rows[1280,'rank'],rows[1920,'rank']
        self.assertEqual((a['correct'],a['abstained'],a['missed']),(5,5,5))
        self.assertEqual((b['correct'],b['gained'],b['lost']),(9,5,1))
        self.assertEqual({r['paired'] for r in rows.values()},{9})
        self.assertEqual(a['paired_deg95'],60.)
        side = all_rows(output,'paired','secondary')
        self.assertEqual({r['projected'] for r in side.values()},{14})
        self.assertEqual(side[1280,'rank']['wrong'],5)
        absolute = all_rows(output,'coverage','secondary')
        self.assertEqual(absolute[1280,'rank']['projected'],15)
        self.assertEqual(absolute[1920,'rank']['projected'],14)
        self.assertEqual(len(output['errors']),10)
        for r in all_rows(output,'timing').values():
            self.assertEqual((r['frames'],r['over_budget'],r['ms50']),(15,5,20.))
        red = next(r for r in output['paint'] if r['width']==1920 and r['coat']=='red')
        self.assertEqual((red['both_stock_correct'],red['kept'],red['missed'],red['type_changes']),(2,1,1,1))

    def test_paint_separates_type_and_state(self):
        group = {coat:{0:('correct','DA42'),1:('abstain',None)} for coat in audit.COATS}
        group['repeat'][1] = 'miss',None
        group['blue'][0] = 'wrong','DA62'
        result = audit.paint_changes({('DA42','landing',(1280,'rank')):group})
        rows = {r['coat']:r for r in result}
        self.assertEqual((rows['repeat']['type_changes'],rows['repeat']['state_changes']),(0,1))
        self.assertEqual((rows['blue']['wrong'],rows['blue']['both_stock_correct']),(1,1))

    def test_unpaired_or_overridden_output_rejected(self):
        item,group = next(cases())
        with self.assertRaisesRegex(ValueError,'all five'):
            audit.aggregate([(item,group)])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            audit.aggregate([(item,group)]*2)
        shot = group[1920,'rank'][1][0]
        shot['observations'][0]['model'] = 'B739'
        with self.assertRaisesRegex(ValueError,'unmodified'):
            audit.analyze(item,group)
        shot['t'] = -1
        with self.assertRaisesRegex(ValueError,'exposure'):
            audit.analyze(item,group)
        del group[1920,'rank']
        with self.assertRaisesRegex(ValueError,'both methods'):
            audit.analyze(item,group)

    def test_invalid_receipts_fail_before_references(self):
        plan = dict(test=True)
        case = ('DA42','landing','blue',1280,'rank')
        with TemporaryDirectory() as tmp,patch.object(audit,'schedule',return_value=[case]), \
             patch.object(audit,'reference_scene') as reference:
            folder = Path(tmp)
            clip = audit.name(*case[:-1])
            file = folder/(clip+'_rank.json')
            key = dict(plan=identifier(plan),clip=clip,method='rank')
            commit(file,dict(identity=key,frames=[dict(frame=i) for i in range(540)]))
            commit(folder/'complete.json',dict(plan=identifier(plan),records={file.name:'changed'}))
            with self.assertRaisesRegex(ValueError,'changed record'):
                list(audit.recordings(folder,plan))
            reference.assert_not_called()

    def test_publish_completed_once(self):
        with TemporaryDirectory() as tmp,patch.object(audit,'bind',return_value={}) as bind, \
             patch.object(audit,'recordings',return_value=cases()):
            root = Path(tmp)
            with self.assertRaises(ValueError):
                audit.audit(root)
            bind.assert_not_called()
            write_once(root/'complete.json',{})
            audit.audit(root)
            out = root/'audit'
            receipt = read(out/'receipt.json')
            self.assertEqual(receipt['tables'],{p.name:digest(p) for p in out.glob('*.csv')})
            with self.assertRaises(ValueError):
                audit.audit(root)
