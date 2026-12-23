from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import check_pass,pass_protocol
from .pass_panels import panels
from .pass_report import geometry
from .reserve_protocol import write_once
from .test_pass_panels import fixture
from .test_analytic_pass import EXAMPLE


class ProtocolTests(unittest.TestCase):
    def test_checkout_conventions(self):
        with TemporaryDirectory() as tmp:
            for suffix in ('.py','.json','.md','.bin'):
                path = Path(tmp)/('input'+suffix)
                path.write_bytes(b'abc\r\n')
                old = pass_protocol.fingerprint_file(path)
                path.write_bytes(b'abc\n')
                self.assertEqual(old==pass_protocol.fingerprint_file(path),suffix!='.bin')

    def test_reject_uncommitted_or_changed_inputs_before_sampling(self):
        with patch('airwatch.pass_schedule.np.random.default_rng',side_effect=AssertionError):
            plan = pass_protocol.design('joint5')
            self.assertEqual(plan['stations'],680)
            self.assertEqual(plan['primary'],[list(t) for t in check_pass.PRIMARY])
            self.assertEqual(plan['cases'],[list(t) for t in check_pass.CASES])
            with TemporaryDirectory() as tmp:
                folder = Path(tmp)
                path = folder/'fixture.json'
                write_once(path,plan)
                with patch.object(pass_protocol,'PLAN',path), patch.object(pass_protocol,'PROJECT',folder), \
                     patch.object(pass_protocol,'design',return_value=plan), \
                     patch('airwatch.pass_protocol.subprocess.run') as show:
                    show.return_value.stdout = b'old plan'
                    with self.assertRaises(ValueError):
                        pass_protocol.require()
                    show.return_value.stdout = path.read_bytes()
                    self.assertEqual(pass_protocol.require(),plan)
                    edited = deepcopy(plan)
                    edited['floor'][0] += 1.
                    path.write_text(json.dumps(edited),encoding='utf8')
                    with self.assertRaises(ValueError):
                        pass_protocol.require()

    def test_check_denominators_and_missing_measures(self):
        spec,meta = fixture()
        a = geometry(spec,dict(meta,path=vars(EXAMPLE),redraws=0))
        self.assertEqual(a['speed_mps'],EXAMPLE.speed_mps)
        data = panels([(spec,meta)],('peak','joint5'))[0]
        for r in data:
            check_pass.counts(r,1)
            check_pass.quantitative(r)
        with self.assertRaises(ValueError):
            check_pass.counts(dict(data[0],silent=1),1)
        with self.assertRaises(ValueError):
            check_pass.quantitative(dict(data[0],time_p50=4.))
