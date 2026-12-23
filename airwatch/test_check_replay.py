import unittest

from . import check_delivery,check_rates,delivery_report,rate_report
from .test_delivery_campaign import row
from .test_rate_campaign import fixture


class CheckDeliveryTests(unittest.TestCase):
    def test_paired_control_and_time_accounting(self):
        records = []
        clip = 'WX_Heavy_landing_DA42'
        for profile in check_delivery.PROFILES:
            for case in check_delivery.CASES:
                for hold in check_delivery.HOLDS:
                    r = row(case,hold)
                    alert = case=='side25' and hold>=250
                    if alert:
                        r.update(raw_s=1.,measurement_s=1.,raw_in_time=True,alert_s=1.+hold/1000.)
                    records.append(dict(r,clip=clip,weather='WX_Heavy',phase='landing',actor='DA42',
                                        control_alarm=False,profile=profile,
                                        standard_s=1.25 if case=='side25' else None))
        data = list(delivery_report.summarize(records))
        self.assertEqual(check_delivery.reconcile(data,[clip],1),75)
        for key in ('early','reports_released','vs250_both','measured','rejected_in_time'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                check_delivery.reconcile([dict(data[0],**{key:data[0][key]+1}),*data[1:]],[clip],1)


class CheckRateTests(unittest.TestCase):
    def test_signed_denominators_and_inventory(self):
        clip = 'WX_Heavy_landing_DA42'
        trial = list(fixture())
        rows = []
        for noise in (False,True):
            for seed in (0,1):
                rows.extend(rate_report.pair(dict(seed=seed,noise=noise,clip=clip),trial))
        data = list(rate_report.summarize(rows))
        self.assertEqual(check_rates.reconcile(data,[clip],2),864)
        for key in ('late','confirmed','alerts','median_error_mps_n','pending_early'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                check_rates.reconcile([dict(data[0],**{key:999}),*data[1:]],[clip],2)
