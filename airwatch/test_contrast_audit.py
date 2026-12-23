from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import contrast_audit as audit
from .reserve_protocol import digest,identifier,read,write_once
from .reserve_run import commit
from .test_reserve_audit import fixture


def samples():
    for coat in audit.COATS:
        _,_,scene,arms = fixture()
        group = {}
        for mode in audit.MODES:
            frames = deepcopy(arms['analyzer'])
            for f in frames:
                f['filter_ms'] = 2.
            if coat=='blue' and mode=='luma':
                frames[0]['observations'][0].update(model='DA62',visual_model='DA62')
            if coat=='red' and mode=='midrange_local':
                frames[0]['observations'].pop(0)
            if coat=='repeat' and mode=='midrange':
                frames[-1]['observations'][0].update(model=None,visual_model=None)
            group[mode] = frames
        yield ('DA42','landing',coat),scene,group


class ContrastAuditTests(TestCase):
    def test_cli_takes_lock_before_loading_records(self):
        with patch.object(audit,'lock') as guard,patch.object(audit,'audit',side_effect=ValueError('unfinished')) as run:
            with self.assertRaisesRegex(ValueError,'unfinished'):
                audit.main(['Example','--control','Other'])
            guard.assert_called_once_with('contrast_replay.lock')
            guard.return_value.__enter__.assert_called_once()
            run.assert_called_once_with(audit.ROOT/'Example',audit.ROOT/'Other')

    def test_control_drift_is_reported(self):
        _,_,frames = next(samples())
        old = frames['luma']
        new = deepcopy(old)
        new[1]['compute_ms'] += 3
        self.assertEqual(audit.concordance(old,new)['observation_differences'],0)
        new[0]['observations'][0]['ray_enu'][0] += .001
        result = audit.concordance(old,new)
        self.assertEqual((result['observation_differences'],result['label_or_track_differences']),(1,0))
        new[-1]['observations'][0]['visual_model'] = 'B739'
        self.assertEqual(audit.concordance(old,new)['label_or_track_differences'],1)
        new[1]['t'] += .01
        with self.assertRaisesRegex(ValueError,'exposure'):
            audit.concordance(old,new)

    def test_identical_controls_and_all_paint_stability(self):
        output = audit.compare(samples())
        data = {r['method']:r for r in output['stability']}
        self.assertEqual({r['common_controls'] for r in data.values()},{1})
        self.assertEqual(data['luma']['paint_wrong'],1)
        self.assertEqual(data['midrange_local']['paint_missed'],1)
        self.assertEqual(data['luma_local']['paint_correct'],3)
        self.assertEqual(data['luma_local']['all_correct'],2)
        self.assertEqual(data['midrange']['all_correct'],1)
        self.assertEqual((data['midrange']['gained'],data['midrange']['lost']),(1,1))
        primary = {r['method']:r for r in output['quality']
                   if r['actor']==r['coat']=='all' and r['role']=='target'}
        self.assertEqual({r['paired'] for r in primary.values()},{9})
        self.assertEqual(primary['midrange_local']['missed'],6)
        self.assertEqual(primary['midrange']['abstained'],1)
        self.assertEqual(primary['luma']['wrong'],1)
        self.assertEqual(len(output['errors']),1)
        self.assertEqual(sum(r['count'] for r in output['confusion']),58)
        effects = {(r['baseline'],r['variant']):r for r in output['effects']
                   if r['actor']==r['coat']=='all' and r['role']=='target'}
        self.assertEqual(len(effects),4)
        self.assertEqual(effects['luma','midrange']['removed_wrong'],1)
        self.assertEqual(effects['luma_local','midrange_local']['lost'],1)
        for (a,b),r in effects.items():
            self.assertEqual(primary[b]['correct']-primary[a]['correct'],r['gained']-r['lost'])
            self.assertEqual(primary[b]['wrong']-primary[a]['wrong'],r['new_wrong']-r['removed_wrong'])
        with self.assertRaises(ValueError):
            list(audit.effects([[]]*3))

    def test_percentiles_of_sums_not_sums_of_percentiles(self):
        stats = audit.costs([(32.,1.),(1.,32.),(1.,33.)])
        self.assertEqual(stats['ms50'],33.)
        self.assertEqual(stats['over_budget'],1)
        self.assertLess(stats['ms95'],stats['filter_ms95']+stats['compute_ms95'])
        for values in [[],[(1.,)],[(1.,-1.)],[(float('nan'),5.)]]:
            with self.assertRaises(ValueError):
                audit.costs(values)

    def test_missing_finish_or_exposure_drift_fails(self):
        clips = list(samples())
        with self.assertRaisesRegex(ValueError,'all five'):
            audit.compare(clips[:-1])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            audit.compare([clips[0],clips[0]])
        clips[-1][-1]['luma_local'][1]['t'] += .1
        with self.assertRaisesRegex(ValueError,'exposures'):
            audit.compare(clips)
        one = next(samples())
        one[-1]['luma'][0]['observations'][0]['model'] = 'C172P'
        with self.assertRaisesRegex(ValueError,'override'):
            audit.compare([one])

    def test_receipt_and_publication(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            control = folder/'baseline'
            control.mkdir()
            plan = dict(example=1)
            write_once(folder/'plan.json',plan)
            with self.assertRaisesRegex(ValueError,'completed'):
                audit.audit(folder,control)
            commit(folder/'complete.json',dict(plan=identifier(plan),records={'abc':'123'}))
            self.assertEqual(audit.receipt(folder,plan),{'abc':'123'})
            with self.assertRaises(ValueError):
                audit.receipt(folder,dict(example=2))
            write_once(control/'complete.json',{})
            with patch.object(audit,'manifest',return_value=plan), \
                 patch.object(audit,'checked',return_value=({},[dict(frames=3)])), \
                 patch.object(audit,'scenes',return_value=samples()):
                audit.audit(folder,control)
                out = folder/'audit'
                receipt = read(out/'receipt.json')
                self.assertEqual(receipt['tables'],{p.name:digest(p) for p in out.glob('*.csv')})
                with self.assertRaises(ValueError):
                    audit.audit(folder,control)
