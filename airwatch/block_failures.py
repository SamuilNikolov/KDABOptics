"""Attribute first-response losses without treating repeated synthetic images as independent."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import block_camera as study, local_replay
from .block_camera_report import score
from .check_block_camera import METRICS,rows,verify
from .recordings import read
from .reserve_protocol import identifier,digest,write_once
from .score import table

OUTCOMES = ('control_unavailable','control_active','no_window','no_peak_window','silent',
            'wrong','unknown','opposite','late','imprecise','accurate')
METHODS = ('angle60','robust45')


def outcome(data,c,m):
    control = data['noisy']['methods'][m]
    event = data[c]
    first = event['methods'][m]['first']
    if not data['noisy']['ready']:
        return 'control_unavailable'
    if control['early'] or control['first']:
        return 'control_active'
    if not event['ready']:
        return 'no_window'
    if not first:
        return 'silent' if event['eligible'] else 'no_peak_window'
    if first['quality']!='verified':
        return first['quality']
    if not first['aligned']:
        return 'opposite'
    if first['time']>2.:
        return 'late'
    return 'imprecise' if first['error']>5. else 'accurate'


def assess(entries):
    groups = defaultdict(Counter)
    for s,r in entries:
        for c in study.CASES[3:]:
            ref = score(r,c,'angle60')['accurate']
            for m in METHODS:
                why = outcome(r,c,m)
                hit = why=='accurate'
                if hit!=score(r,c,m)['accurate']:
                    raise ValueError('incompatible endpoint')
                cnt = groups[s['profile'],c,m,s['clip']]
                cnt[why] += 1
                cnt['gained'] += hit and not ref
                cnt['lost'] += ref and not hit
    for (p,c,m,clip),counts in sorted(groups.items()):
        yield dict(profile=p,case=c,method=m,clip=clip,
                   **{k:counts[k] for k in (*OUTCOMES,'gained','lost')})


def combine(data,reference,clips):
    pairs = defaultdict(dict)
    for r in data:
        key = r['profile'],r['case'],r['method']
        vals = Counter({k:int(r[k]) for k in (*OUTCOMES,'gained','lost')})
        if (r['clip'] in pairs[key] or min(vals.values())<0 or sum(vals[k] for k in OUTCOMES)!=12
                or vals['gained']>vals['accurate'] or vals['lost']>12-vals['accurate']):
            raise ValueError('invalid per-clip partition')
        pairs[key][r['clip']] = vals
    for row in reference:
        p,c,m = row['profile'],row['case'],row['method']
        if row['scope']!='all' or m not in METHODS or c not in study.CASES[3:]:
            continue
        group = pairs.pop((p,c,m))
        if set(group)!=set(clips) or len(group)!=24:
            raise ValueError('incorrect clip set')
        counts = Counter()
        for vals in group.values():
            counts.update(vals)
        if (counts['accurate']!=int(row['accurate']) or counts['lost']!=int(row['accurate_lost'])
                or counts['gained']!=int(row['accurate_gained']) or int(row['stations'])!=288):
            raise ValueError('paired totals changed')
        diff = [a['gained']-a['lost'] for a in group.values()]
        hits = [a['accurate'] for a in group.values()]
        yield dict(profile=p,case=c,method=m,**{k:counts[k] for k in (*OUTCOMES,'gained','lost')},
                   clips_better=sum(d>0 for d in diff),clips_worse=sum(d<0 for d in diff),
                   clips_no_hits=hits.count(0),clips_all_hits=hits.count(12),
                   drop_one_low=sum(hits)-max(hits),drop_one_high=sum(hits)-min(hits))
    if pairs:
        raise ValueError('unmatched arms')


def publish(folder,out):
    verify()
    base = METRICS/'block_891'
    manifest = read(base/'manifest.json')
    plan = manifest['plan']
    if plan!=read(folder/'plan.json') or out.exists():
        raise ValueError('wrong plan or output path')
    jobs = [dict(clip=c,seed=i,profile=p) for i in range(12) for c in sorted(plan['clips'])
            for p in plan['profiles']]
    entries = list(local_replay.collect(folder,jobs,study.validate))
    if identifier([identifier([s,r]) for s,r in entries])!=manifest['rows']:
        raise ValueError('different receipts')
    data = list(assess(entries))
    summary = list(combine(data,rows(base/'summary.csv'),plan['clips']))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        files = {}
        for name,content in [('clips.csv',data),('summary.csv',summary)]:
            path = dest/name
            table(path,content)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            files[name] = digest(path)
        write_once(dest/'manifest.json',dict(lf_tables=files,archive=digest(base/'manifest.json'),
                   report=digest(Path(__file__)),comparisons=len(entries)*len(METHODS)*len(study.CASES[3:])))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',required=True,type=Path)
    a = p.parse_args()
    publish(a.folder,a.publish)
