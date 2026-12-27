"""Offline timing and evidence audit for one fixed-camera track, up to 20 seconds."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

from . import image_broad as model
from . import image_quality_stream as stream

RULES = ('source','recalibrated','direction','distance')


def distribution(values):
    if not values:
        return None
    low,mid,p95,high = np.percentile(values,[0,50,95,100])
    return dict(n=len(values),minimum=round(float(low),6),median=round(float(mid),6),
                p95=round(float(p95),6),maximum=round(float(high),6))


class Audit(stream.SourceReader):
    """Run the four frozen rules on the same delivered pair. No identity or truth output."""
    def __init__(self):
        self.prior = model.source_model()
        self.spec = model.validate(json.loads(model.MODEL.read_text()))
        super().__init__(model.base.band.load_models(),'s99','direction',
                         self.spec['cuts']['direction']['cut'])

    def reset(self):
        super().reset()
        self.arrivals = []
        self.delivery = []
        self.sample_age = []
        self.api_gaps = []
        self.offsets = []
        self.sources = Counter()
        self.counts = dict.fromkeys(('missing','untrusted','future','accepted','after_api',
                                     'duplicate','retreat','delivered_frame','usable_link',
                                     'linked_pair','same_sign'),0)
        self.candidates = dict.fromkeys(RULES)
        self.last_sample = None

    def frame(self,arrival,t,objects):
        super().frame(arrival,t,objects)
        self.arrivals.append(arrival-t)

    def report(self,release,api,sample,point,velocity,time_source='unknown'):
        if len(self.delivery)>=128:
            raise ValueError('expected a single short track')
        if sample is not None and (isinstance(sample,bool) or not isinstance(sample,(int,float))
                                   or not np.isfinite(sample)):
            raise ValueError('invalid sample')
        self.current = release
        self.accepted = time_source=='position' and sample is not None and sample<=release
        last = self.last_report
        result = super().report(release,api,sample,point,velocity,time_source)
        self.sources[time_source] += 1
        self.delivery.append(release-api)
        if last:
            self.api_gaps.append(api-last[1])
        if not self.accepted:
            reason = 'missing' if sample is None else 'untrusted' if time_source!='position' else 'future'
            self.counts[reason] += 1
        else:
            self.counts['accepted'] += 1
            self.counts['after_api'] += int(sample>api)
            self.sample_age.append(release-sample)
            if self.last_sample is not None:
                self.counts['retreat'] += int(sample<self.last_sample)
                self.counts['duplicate'] += int(sample==self.last_sample)
            self.last_sample = sample
        return result

    def score(self,arrays):
        a,b = model.base.sparse.epoch.compare(*arrays,np.zeros(len(arrays[0]),int),
                                              model.base.geometry.SIGMA,floor=model.base.geometry.FLOOR)
        x = model.base.features(a,b,arrays[0][:,:2],arrays[1])
        scores = model.screens(a,b,x,self.models,self.prior,self.spec['weights'])
        if self.accepted:
            if arrays[4][-1]:
                self.counts['delivered_frame'] += 1
                self.offsets.append(abs(arrays[2][-1]-arrays[1][-1]))
            self.counts['usable_link'] += int(a['valid'][-1])
            self.counts['linked_pair'] += int(b['motion'][0][-1])
            self.counts['same_sign'] += int(x[0][-1])
            for rule in RULES:
                ok,z,point = scores[rule]
                if self.candidates[rule] is None and ok[-1] and abs(z[-1])>self.spec['cuts'][rule]['cut']:
                    self.candidates[rule] = dict(release_s=float(self.current),
                                                 exposure_s=float(arrays[2][-1]),
                                                 displacement_m=float(point[-1]))
        return a,scores['direction']

    def summary(self):
        if not self.delivery:
            reason = 'no_reports'
        elif not self.counts['accepted']:
            reason = 'no_position_times'
        elif not self.counts['delivered_frame']:
            reason = 'no_frame_in_time'
        elif not self.counts['usable_link']:
            reason = 'no_usable_bearing'
        elif not self.counts['linked_pair']:
            reason = 'no_linked_pair'
        elif not self.counts['same_sign']:
            reason = 'no_agreement_over_10m'
        elif not any(self.candidates.values()):
            reason = 'below_thresholds'
        else:
            reason = 'candidate_for_review'
        return dict(status=reason,reports=len(self.delivery),frames=len(self.arrivals),
                    sources=dict(self.sources),counts=dict(self.counts),
                    timing_s=dict(frame_delay=distribution(self.arrivals),
                                  api_gap=distribution(self.api_gaps),
                                  release_minus_api=distribution(self.delivery),
                                  release_minus_sample=distribution(self.sample_age),
                                  absolute_frame_offset=distribution(self.offsets)),
                    candidates=dict(self.candidates))


def audit(events):
    reader = Audit()
    for v in events:
        if 'arrival' in v:
            reader.frame(**v)
        else:
            reader.report(**v)
    return reader.summary()


def verify(ds,channel):
    from .image_epoch_check import verify_decisions
    reader = Audit()
    tags,raw,reject,_ = model.fixture(ds,channel,model.SALT)
    arms = model.decisions(ds,tags,reader.spec,reader.models,reader.prior)
    flags = iter(reject.tolist()*3)
    statuses = Counter()
    totals = Counter()
    used = 0
    # Use a fresh episode state, retaining only immutable weights between replays.
    class Tagged(Audit):
        def report(self,*args):
            return super().report(*args,time_source='unknown' if next(flags) else 'position')
    instance = Tagged()
    def compare():
        j,i = divmod(used-1,len(ds[1]))
        summary = instance.summary()
        statuses[summary['status']] += 1
        totals.update(summary['counts'])
        for name,item in summary['candidates'].items():
            expected = arms[name][j]
            if bool(item)!=expected['issued'][i]:
                raise AssertionError(('decision',name,j,i))
            if item and (item['release_s']!=expected['time'][i] or
                         abs(item['displacement_m']-expected['point'][i])>1.e-6):
                raise AssertionError(('value',name,j,i))
    def create():
        nonlocal used
        if used:
            compare()
        used += 1
        instance.reset()
        return instance
    stats = verify_decisions(ds,raw,arms['direction'],create)
    compare()
    if next(flags,None) is not None or used!=stats['histories']:
        raise AssertionError('incomplete replay')
    return dict(stats,counts=dict(totals),status=dict(statuses),methods=len(RULES))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float,help='signed displacement in metres')
    mode.add_argument('--check',type=Path,help='local study folder for replay verification')
    p.add_argument('--count',type=int,default=2)
    p.add_argument('--channel',choices=model.CHANNELS,default='large')
    p.add_argument('--source',choices=stream.proxy.SOURCES,default='position',
                   help='timestamp source for demo events only')
    p.add_argument('--view',choices=('approach','crossing'),default='crossing')
    a = p.parse_args()
    if a.check:
        panels = model.base.defense.repeat
        ds = panels.data(a.check,count=a.count,name=panels.BROAD)
        result = verify(ds,a.channel)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else stream.demo(a.demo,a.source,a.view)
        result = audit(events)
    print(json.dumps(result,allow_nan=False,indent=2))
