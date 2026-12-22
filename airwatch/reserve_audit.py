"""Score a completed, pinned comparison. No detector or report feed is invoked."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .recordings import MODELS,STORE,read
from .reserve_protocol import DEST,bind,identifier,write_once,digest
from .reserve_run import verified,schedule
from .score import table
from .track_audit import reference_scene
from .weather_campaign import lock
from .weather_fleet import measure,summary


ARMS = ('baseline','analyzer')
EXTRA = ('edge_calls','duplicate_calls','unexplained_calls','identity_changes')


def checked_records(root,index):
    """Verify both records of every clip before making any reference comparisons."""
    complete = read(root/'complete.json')
    data = complete['data']
    fingerprint = identifier(index)
    if (identifier(data)!=complete['sha256'] or data['index']!=fingerprint
            or data['records'].keys()!=index['clips'].keys() or not data['records']):
        raise ValueError('invalid completion receipt or input set')
    result = {}
    for i,(clip,arm) in enumerate(schedule(index)):
        pair = data['records'][clip]
        if set(pair)!=set(ARMS) or pair[arm]['file']!=f'{i:02d}.json':
            raise ValueError('missing arm or unexpected order')
        path = root/'observations'/pair[arm]['file']
        identity = dict(index=fingerprint,clip=clip,arm=arm)
        _,checksum = verified(path,identity)
        if checksum!=pair[arm]['sha256']:
            raise ValueError('observation differs from completed run')
        result[clip,arm] = path,identity,checksum
    return result


def completed_clips(root,index,store):
    files = checked_records(root,index)
    for clip,meta in sorted(index['clips'].items()):
        frames = {}
        for arm in ARMS:
            path,key,expected = files[clip,arm]
            frames[arm],checksum = verified(path,key)
            if checksum!=expected:
                raise ValueError('observation changed during evaluation')
        scene = reference_scene(store/clip)
        if scene[1]!=meta['actor']:
            raise ValueError('unexpected reference aircraft')
        yield clip,meta['group'],scene,frames


def timing(costs):
    a = np.asarray(costs,float)
    if not len(a) or not np.isfinite(a).all() or np.any(a<0):
        raise ValueError('invalid analysis times')
    return dict(frames=len(a),over_budget=int((a>1000/30).sum()),
                ms50=round(float(np.median(a)),4),ms95=round(float(np.percentile(a,95)),4))


def compare(clips):
    samples = defaultdict(lambda:[[],[]])
    changes,confusion = Counter(),Counter()
    costs,extra = defaultdict(list),defaultdict(Counter)
    failures = []
    seen = set()
    for clip,group,scene,frames in clips:
        if clip in seen or set(frames)!=set(ARMS):
            raise ValueError('unexpected or duplicate comparison')
        seen.add(clip)
        target = scene[1]
        values = []
        for j,arm in enumerate(ARMS):
            links = []
            stats,obs = measure(scene,frames[arm],links_out=links)
            if j and values[0].keys()!=obs.keys():
                raise ValueError('inconsistent projection sets')
            values.append(obs)
            ms = [r['compute_ms'] for r in frames[arm]]
            for scope in ('all',clip):
                costs[group,scope,arm].extend(ms)
                extra[group,scope,arm].update({k:stats[k] for k in EXTRA})
            for r in links:
                label,ref = r['visual'],r['reference']
                if label!=r['prediction'] or label not in (None,*MODELS):
                    raise ValueError('expected unmodified visual type outputs')
                if label and label!=ref:
                    failures.append(dict(group=group,clip=clip,arm=arm,role=r['match'],
                                         frame=r['frame'],track=r['track'],reference=ref,predicted=label))
                if ref and label:
                    confusion[group,arm,r['match'],ref,label] += 1
            for key in sorted(obs):
                i,ref = key
                role = 'target' if ref==target else 'secondary'
                for category,scope in (('group','all'),('clip',clip),('aircraft',ref)):
                    samples[category,group,scope,role][j].append(obs[key])
                if j:
                    changes[group,role,values[0][key][0],obs[key][0]] += 1
    if not seen:
        raise ValueError('no completed trials')
    output = defaultdict(list)
    for (level,group,scope,role),pair in sorted(samples.items()):
        for arm,result in zip(ARMS,summary(pair),strict=True):
            output[level].append(dict(group=group,scope=scope,role=role,arm=arm,**result))
    for key,ms in sorted(costs.items()):
        group,scope,arm = key
        output['timing'].append(dict(group=group,scope=scope,arm=arm,**timing(ms),**extra[key]))
    output['transitions'] = [dict(group=g,role=r,baseline=a,analyzer=b,count=n)
                             for (g,r,a,b),n in sorted(changes.items())]
    output['confusion'] = [dict(group=g,arm=a,role=r,reference=ref,predicted=label,count=n)
                           for (g,a,r,ref,label),n in sorted(confusion.items())]
    if failures:
        output['errors'] = failures
    return output


def audit(token,root=DEST,store=STORE):
    dest = root/'audit'
    if dest.exists() or not all((root/k).is_file() for k in ('frozen.json','inputs.json','complete.json')):
        raise ValueError('expected a completed, unaudited trial')
    plan,index = bind(token,root,store)
    output = compare(completed_clips(root,index,store))
    with TemporaryDirectory(dir=root) as work:
        pending = Path(work)/'audit'
        pending.mkdir()
        for name,records in output.items():
            if records:
                table(pending/(name+'.csv'),records)
        write_once(pending/'receipt.json',dict(protocol=identifier(plan),inputs=identifier(index),
                   results={p.name:digest(p) for p in sorted(pending.glob('*.csv'))}))
        pending.rename(dest)
    return output['group']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('token')
    a = p.parse_args()
    with lock('reserve.lock'):
        for r in audit(a.token):
            print(*(r[k] for k in ('group','role','arm','projected','correct','wrong','missed','abstained',
                                    'paired','paired_deg95')))


if __name__=='__main__':
    main()
