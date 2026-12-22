"""Compare secondary type calls where at least one replay localized the aircraft.

One exposure means one (clip, frame, reference aircraft). A miss is a missing
association opposite a localized observation. These audits cannot measure
absolute recall because exposures missed by both runs are absent.
"""
import argparse
from collections import Counter,defaultdict
import csv
from itertools import product

from .recordings import MODELS
from .score import table
from .weather_data import ROOT

GROUPS = ('WX_Heavy','M4','M6')
STATES = ('miss','abstain','correct','wrong')


def group(clip):
    run,name = clip.split('/')
    if not name or '..' in clip or '\\' in clip:
        raise ValueError('invalid recording')
    if run in ('WX_Heavy_departure','WX_Heavy_landing'):
        return 'WX_Heavy'
    if run.startswith(('M4_','M6_')):
        return run[:2]
    raise ValueError('development recordings only')


def load(path):
    clips,expected = {},{}
    with (path/'tracks.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            clip,actor = r['clip'],r['actor']
            if clip in clips or actor not in MODELS or int(r['n'])<=0:
                raise ValueError('invalid recording audit')
            clips[clip] = group(clip),actor,int(r['n'])
            expected[clip] = tuple(int(r[k]) for k in ('secondary','secondary_calls','secondary_correct'))
    for run in ('WX_Heavy_departure','WX_Heavy_landing','M4_','M6_'):
        if sorted(actor for clip,(_,actor,_) in clips.items() if clip.startswith(run))!=sorted(MODELS):
            raise ValueError('incomplete recording set for '+run)
    outcomes = {}
    counts = defaultdict(Counter)
    with (path/'associations.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            clip = r['clip']
            if clip not in clips:
                raise ValueError('unexpected recording')
            if r['match']!='secondary':
                continue
            ref,prediction = r['reference'],r['prediction']
            frame = int(r['frame'])
            if frame<0 or ref not in MODELS or ref==clips[clip][1] or prediction not in ('',*MODELS):
                raise ValueError('invalid secondary observation')
            key = clip,frame,ref
            if key in outcomes:
                raise ValueError('duplicate secondary exposure')
            state = 'abstain' if not prediction else 'correct' if prediction==ref else 'wrong'
            outcomes[key] = state
            counts[clip][state] += 1
    for clip,totals in expected.items():
        c = counts[clip]
        if (sum(c.values()),c['correct']+c['wrong'],c['correct'])!=totals:
            raise ValueError('secondary associations disagree with tracks for '+clip)
    return clips,outcomes


def summarize(pairs):
    n = sum(pairs.values())
    before = Counter()
    after = Counter()
    for (a,b),count in pairs.items():
        before[a] += count
        after[b] += count
    return dict(union_localized=n,both_localized=n-before['miss']-after['miss'],
                baseline_localized=n-before['miss'],variant_localized=n-after['miss'],
                new_localized=before['miss'],lost_localized=after['miss'],
                new_correct=after['correct']-pairs['correct','correct'],
                lost_correct=before['correct']-pairs['correct','correct'],
                **{prefix+'_'+k:counts[k] for prefix,counts in (('baseline',before),('variant',after))
                   for k in ('correct','wrong','abstain')},
                **{a+'_to_'+b:pairs[a,b] for a,b in product(STATES,repeat=2) if (a,b)!=('miss','miss')})


def compare(baseline,variant):
    clips,a = load(baseline)
    other,b = load(variant)
    if clips!=other:
        raise ValueError('different clips, primary actors or frame counts')
    groups = defaultdict(Counter)
    details = defaultdict(Counter)
    for key in a.keys()|b.keys():
        clip,_,ref = key
        pair = a.get(key,'miss'),b.get(key,'miss')
        groups[clips[clip][0]][pair] += 1
        details[clip,ref][pair] += 1
    runs = dict(baseline=baseline.name,variant=variant.name)
    totals = [dict(**runs,group=g,**summarize(groups[g])) for g in GROUPS]
    rows = [dict(**runs,group=clips[clip][0],clip=clip,primary=clips[clip][1],reference=ref,
                 **summarize(details[clip,ref])) for clip,ref in sorted(details)]
    return totals,rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('baseline')
    p.add_argument('variant')
    a = p.parse_args()
    if not all(x.isidentifier() for x in vars(a).values()):
        p.error('use local experiment names')
    totals,rows = compare(ROOT/a.baseline,ROOT/a.variant)
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'groups.csv',totals)
    table(folder/'by_clip.csv',rows)
    print('Counts cover secondary aircraft localized in either replay. Absolute recall is unknown.')
    for r in totals:
        print(r['group'],r['union_localized'],'in either,',r['both_localized'],'in both,',
              r['new_correct'],'new correct,',r['lost_correct'],'lost correct')
