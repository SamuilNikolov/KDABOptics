"""Test transverse velocity comparisons on unchanged archived camera histories."""
import argparse
from datetime import datetime
from math import isfinite
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import ONSET,END,fingerprint
from .rate_trial import CASES,HZ,SCALES,THRESHOLDS,WINDOWS,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def protocol(source,repeats,verify_code=True):
    base = read(source/'plan.json')
    if (len(base['clips'])!=24 or not 2<=repeats<=base['repeats'] or repeats%2
            or verify_code and base['code']!=fingerprint()):
        raise ValueError('incompatible camera study')
    files = ('rate_campaign','rate_capture','rate_trial','bearing_rate','step_replay',
             'local_replay','reserve_protocol','weather_campaign','recordings')
    code = {'airwatch/'+k+'.py':digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(source=identifier(base),clips=base['clips'],experiment='rates842',split='development',
                repeats=repeats,clean_seeds=[0,1],hz=HZ,cases=list(CASES),windows_s=list(WINDOWS),
                scales=list(SCALES),thresholds_mps=list(THRESHOLDS),code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for name in sorted(plan['clips']):
            yield dict(seed=seed,clip=name,noise=True)
            if seed in plan['clean_seeds']:
                yield dict(seed=seed,clip=name,noise=False)


def validate(spec,rows):
    expected = [(c,w,k,t) for c in CASES for w in WINDOWS for k in SCALES for t in THRESHOLDS]
    if [(r['case'],r['window_s'],r['scale'],r['threshold_mps']) for r in rows]!=expected:
        raise ValueError('incomplete velocity comparisons')
    paired = {}
    thresholds = {}
    for r in rows:
        w,s,t = r['window_s'],r['scale'],r['threshold_mps']
        signature = tuple(r[k] for k in ('status','opportunities','verified','unverified','late',
                                         'withheld','votes','settled_votes','early','pending_early'))
        if signature!=paired.setdefault((w,s,t),signature):
            raise ValueError('velocity intervention affected tracking or prehistory')
        n = r['opportunities']
        if (n!=(END-ONSET)*HZ or sum(r['status'].values())!=n or min(r['status'].values())<0
                or sum(signature[2:6])!=n or min(signature[2:6])<0
                or not 0<=r['settled_votes']<=r['votes']<=r['verified']<=r['status'].get('verified',0)
                or r['pending_early'] and not r['early']):
            raise ValueError('invalid packet counts')
        measures = tuple(r[k] for k in ('expected_p50','error_p50','error_p95','lag_p50',
                                         'right_mps','up_mps'))
        if any((x is not None)!=bool(r['verified']) or x is not None and not isfinite(x) for x in measures):
            raise ValueError('inconsistent velocity estimate')
        if r['verified']:
            norm,median,tail,lag = measures[:4]
            if (not 0<=median<=tail or lag<w/2-1.e-6 or norm<0
                    or r['case'] in ('nominal','radial10') and norm>1.e-6
                    or r['case'].startswith('side') and abs(norm-int(r['case'][4:]))>1.e-6):
                raise ValueError('bad projected shift, delay or error')
        first,verified,settled = r['first_s'],r['verified_s'],r['settled_s']
        if (first is not None and not w/2-1.e-6<=first<END-ONSET
                or r['first_unverified']!=(first is not None and verified is None)
                or verified is not None and (not r['votes'] or verified!=first)
                or settled is not None and (r['settled_unverified'] or not r['settled_votes']
                                             or first is None or not first<=settled<END-ONSET)
                or r['settled_unverified'] and first is None):
            raise ValueError('inconsistent attribution or latency')
        key = r['case'],w,s
        if key in thresholds:
            previous,values = thresholds[key]
            if measures!=values or first is not None and (previous is None or previous>first):
                raise ValueError('threshold changed estimates or produced an earlier response')
        thresholds[key] = first,measures


def run(source,folder,until,repeats):
    if source.resolve()==folder.resolve():
        raise ValueError('choose a separate output')
    plan = protocol(source,repeats)
    fleet = Fleet()
    def evaluate(spec):
        name = spec['clip']
        return list(block(fleet,verified_clip(source,name),name,spec['seed'],spec['noise']))
    return local_replay.run(folder,until,plan,schedule(plan),evaluate,validate)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    parser.add_argument('--repeats',type=int,default=12)
    args = parser.parse_args()
    run(args.source,args.folder,args.until,args.repeats)
