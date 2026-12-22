"""Replay a causal motion check and account for every accepted or withheld observation."""
import argparse
from collections import defaultdict,Counter
import csv
from itertools import zip_longest

from .recheck import ClutterCheck
from .recordings import read
from .replay_delta import load
from .score import table
from .weather_data import ROOT


def checked(frames,verified=None):
    check = ClutterCheck()
    verify = verified is not None
    for row,other in zip_longest(frames,verified if verify else ()):
        if verify and (row is None or other is None or (row['t'],row['frame'])!=(other['t'],other['frame'])):
            raise ValueError('frame clock mismatch')
        obs = row['observations']
        if any('clutter_check' in o for o in obs):
            raise ValueError('pass the ungated replay first')
        before = [o['visual_model'] for o in obs]
        check.step(obs,row['t'])
        if verify and obs!=other['observations']:
            raise ValueError('live and saved decisions differ at frame '+str(row['frame']))
        for original,o in zip(before,obs):
            yield (row['frame'],o['track']),original,o['clutter_check'] or 'kept'


def audit(folder,groups,verify):
    refs = defaultdict(dict)
    with (folder/'associations.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            clip = row['clip'].replace('/','_')
            key = int(row['frame']),int(row['track'])
            if key in refs[clip]:
                raise ValueError('duplicate association')
            refs[clip][key] = row
    for group in groups:
        clips,_,_ = load(folder,group)
        stats = defaultdict(Counter)
        for clip in clips:
            path = clip+'.json'
            alt = read(verify/path) if verify else None
            for key,label,reason in checked(read(folder/path),alt):
                ref = refs[clip].pop(key)
                if (label or '')!=ref['visual']:
                    raise ValueError('stale audit')
                match = ref['match']
                if not label:
                    stats[match]['original_abstentions']+=1
                else:
                    tag = 'correct' if ref['reference']==label else 'wrong' if ref['reference'] else 'unmatched'
                    stats[match][reason+'_'+tag]+=1
            if refs[clip]:
                raise ValueError('incomplete observation set')
        for match,counts in sorted(stats.items()):
            yield dict(name=folder.name,group=group,match=match,observations=sum(counts.values()),
                       original_abstentions=counts['original_abstentions'],
                       **{reason+'_'+tag:counts[reason+'_'+tag]
                          for reason in ('kept','limited_support','overlap','uncertain_motion')
                          for tag in ('correct','wrong','unmatched')})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('run')
    p.add_argument('--groups',nargs='+',choices=('WX_Heavy','M4','M6'),default=['WX_Heavy'])
    p.add_argument('--verify',help='identical replay with --clutter-check')
    a = p.parse_args()
    if not all(k.isidentifier() for k in (a.name,a.run,a.verify or 'none')):
        p.error('use local experiment names')
    rows = list(audit(ROOT/a.run,dict.fromkeys(a.groups),ROOT/a.verify if a.verify else None))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'reasons.csv',rows)
    print(sum(r['observations'] for r in rows),'verified observations' if a.verify else 'observations screened')


if __name__=='__main__':
    main()
