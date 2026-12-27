"""Require explicit position measurement times before matching to camera exposures."""
import argparse
import json
from pathlib import Path
import sys

from . import image_proxy as model
from . import image_defense_stream as defense
from . import image_epoch_stream as stream

SOURCES = ('position','pulse','api','receipt','unknown')


class Reader(defense.Reader):
    def report(self,release,api,sample,point,velocity,time_source='unknown'):
        if time_source not in SOURCES:
            raise ValueError('unrecognized timestamp source')
        stamp = sample if time_source=='position' else None
        return super().report(release,api,stamp,point,velocity)


def demo(amount,source):
    for e in defense.previous.demo(amount,0.):
        if 'release' in e:
            e['time_source'] = source
        yield e


def verify(ds,models,band,spec,channel,policy):
    if policy not in ('flagged','incomplete'):
        raise ValueError('expected source quality flags')
    raw,flag,caught = model.simulate(ds,channel)
    reject = flag if policy=='flagged' else caught
    tags = model.filter_tags(raw,ds[3][:,1],policy,suspect=reject)
    calls = model.defense.band.first(ds,tags,models,additional=model.defense.guard.evidence)
    expected = []
    for arm in calls:
        scores = model.defense.scores(arm['x'],arm['evidence'],spec['weights'])
        expected.extend(scores['learned']-spec['cuts']['external']['learned']['strict'])
    # Feed the unfiltered tags and a separate source field for each report.
    flags = iter(reject.tolist()*3)
    class TaggedReader(Reader):
        def report(self,*args):
            return super().report(*args,time_source='unknown' if next(flags) else 'position')
    stats = defense.previous.check_margins(ds,raw,calls,expected,TaggedReader,
                                           (models,band,spec),'score_margin','max_score_difference')
    if next(flags,None) is not None:
        raise AssertionError('not all source labels replayed')
    return stats


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--demo',type=float)
    mode.add_argument('--check',type=Path)
    p.add_argument('--source',choices=SOURCES,default='position')
    p.add_argument('--count',type=int,default=4)
    p.add_argument('--channel',choices=model.CHANNELS,default='mix05')
    p.add_argument('--policy',choices=('flagged','incomplete'),default='flagged')
    a = p.parse_args()
    models,band = model.defense.guard.load_models()
    spec = model.defense.validate(json.loads(model.defense.MODEL.read_text()))
    if a.check:
        data = model.defense.repeat.data(a.check,count=a.count,name=model.defense.repeat.PROXY)
        result = verify(data,models,band,spec,a.channel,a.policy)
    else:
        events = map(json.loads,sys.stdin) if a.demo is None else demo(a.demo,a.source)
        reader = Reader(models,band,spec)
        result = dict(first=stream.replay(reader,events))
    print(json.dumps(result,allow_nan=False))
