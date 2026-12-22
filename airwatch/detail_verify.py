"""Cross-check complete image-detail reports and trace every wrong primary call."""
import argparse
from collections import Counter
from itertools import product

from .decision_timeline import rows
from .detail_diagnosis import ordered,BINS
from .detail_loss import AIRFRAMES,CASES,COATS,PASSES,ROOT,plan,identifier,digest,verify,setup,verified
from .recordings import read
from .score import table
from .track_audit import reference_scene


def failures(key,case,frames,baseline,probe):
    actor,phase,coat = key
    start = frames[0]['t']
    starts = {}
    for frame,(prior,_,_),(reason,_,o) in zip(frames,baseline,probe,strict=True):
        t = frame['t']
        for track in frame['observations']:
            ident = track['track']
            first,last = starts.get(ident,(t,t))
            starts[ident] = (t if t-last>.45 else first,t)
        if reason!='wrong':
            continue
        if o['visual_model'] in (actor,None) or o['track'] not in starts:
            raise ValueError('invalid wrong label')
        best,second = sorted(o['model_scores'].values(),reverse=True)[:2]
        method = 'retained' if o.get('retained') else 'sustained' if o.get('sustained') else 'ordinary'
        yield dict(actor=actor,phase=phase,coat=coat,case=case,frame=frame['frame'],
                   relative_s=round(t-start,6),track=o['track'],age_s=round(t-starts[o['track']][0],6),
                   predicted=o['visual_model'],gap=round(best-second,6),call=method,original=prior)


def check(row,detail):
    if (int(row['projected'])!=540 or int(detail['frames'])!=540
            or sum(int(detail[k]) for k in BINS)!=540
            or int(row['abstained'])!=sum(int(detail[k]) for k in BINS[3:])
            or any(row[k]!=detail[k] for k in ('correct','wrong','missed','lost','gained'))):
        raise ValueError('reports disagree')


def reconcile(folder,diagnosis):
    receipt = read(folder/'complete.json')
    token = identifier(plan())
    if (token!=receipt['plan'] or identifier(read(folder/'plan.json'))!=token or
            any(receipt['tables'][k]!=digest(folder/k) for k in ('summary.csv','timing.csv'))):
        raise ValueError('changed experiment')
    def index(data):
        out = {}
        for row in data:
            key = tuple(row[k] for k in ('actor','phase','coat','case'))
            if key in out:
                raise ValueError('duplicate rows')
            out[key] = row
        return out
    coverage = index(r for r in rows(folder,'summary.csv') if r['role']=='target')
    details = index(rows(diagnosis,'summary.csv'))
    ledger = []
    for key in product(AIRFRAMES,PASSES,COATS):
        for case in CASES:
            check(coverage[*key,case],details[*key,case])
        requested = [c for c in CASES if int(coverage[*key,c]['wrong'])]
        if not requested:
            continue
        actor,phase,coat = key
        path = verify(setup(actor,phase,coat,stepped=True,edge=1920))
        source = {k:digest(path/k) for k in ('Live.mp4','trial.json','timestamps.csv','film.json')}
        scene = reference_scene(path)
        def observations(c):
            name = '_'.join((*key,c))+'.json'
            expected = dict(plan=token,source=source,actor=actor,phase=phase,coat=coat,case=c)
            frames,checksum = verified(folder/name,expected)
            if checksum!=receipt['records'][name]:
                raise ValueError('changed observation file')
            return frames,ordered(scene,frames)
        _,original = observations('original')
        for case in requested:
            frames,data = observations(case)
            bad = list(failures(key,case,frames,original,data))
            if len(bad)!=int(coverage[*key,case]['wrong']):
                raise ValueError('wrong label count changed')
            ledger.extend(bad)
    for case in CASES:
        for k in ('correct','wrong','missed','abstained','lost','gained'):
            count = sum(int(coverage[*key,case][k]) for key in product(AIRFRAMES,PASSES,COATS))
            if count!=int(coverage['all','all','all',case][k]):
                raise ValueError('inconsistent pooled counts')
    return ledger


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('diagnosis')
    p.add_argument('name')
    a = p.parse_args()
    dest = ROOT/a.name
    if not all(v.isidentifier() for v in vars(a).values()) or dest.exists():
        p.error('use local names and a new output folder')
    bad = reconcile(ROOT/a.source,ROOT/a.diagnosis)
    dest.mkdir()
    if bad:
        table(dest/'errors.csv',bad)
    print('Verified',len(bad),'primary errors',Counter(r['predicted'] for r in bad))
