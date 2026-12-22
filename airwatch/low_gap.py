"""Audit DA62 landing recovery and screen weaker sustained decisions without changing the tracker."""
import argparse
from collections import Counter,defaultdict,deque
from math import isfinite
from statistics import median

from .decision_timeline import rows
from .paint_fleet import trials
from .recordings import read,MODELS
from .recheck import SustainedMargin
from .score import table
from .weather_data import ROOT
from .weather_fleet import manifest

FLOORS = (.10,.075,.05,.025)
LANDING = 'WX_Heavy_landing/04_DA62_landing'
WINDOWS = (('full',0,None),('before',0,146),('failure',146,210),('after',210,300),('late',300,None))


def screen(frames,scale,prior_gap=None):
    """Only prior track evidence and a fresh direct silhouette may generate a proposal."""
    if prior_gap is not None and not .18<=prior_gap<=1:
        raise ValueError('expected a prior score gap from .18 to 1')
    anchors = {}
    state = SustainedMargin()
    last,stamp = -1,float('-inf')
    events = {}
    for f in frames:
        i,t = f['frame'],f['t']
        if i<=last or not isfinite(t) or t<=stamp:
            raise ValueError('invalid replay clock')
        last,stamp = i,t
        state.prune(t)
        anchors = {k:v for k,v in anchors.items() if k in state.state}
        for o in f['observations']:
            key = i,o['track']
            if key in events or key[1] is None:
                raise ValueError('missing or duplicate track')
            label,leader = o['visual_model'],o['candidate']
            scores = o['model_scores']
            if (set(scores)!=set(MODELS) or not all(map(isfinite,scores.values()))
                    or (leader and scores.get(leader)!=max(scores.values())) or (label and leader!=label)):
                raise ValueError('inconsistent type scores')
            first,second = sorted(scores.values(),reverse=True)[:2]
            gap = first-second
            supported = state.eligible(key[1],t,o.get('rechecked',False))
            ready = (leader and leader==supported and not o['clutter_check'] and o['width_px']*scale>=60
                     and not o['startup_withheld'] and first>=.39)
            if o.get('sustained') and (not ready or not label):
                raise ValueError('cannot reconstruct the recorded sustained support')
            opportunity = bool(ready and not label and .025<=gap<.10)
            if prior_gap is not None:
                previous = state.state.get(key[1])
                if not previous or previous[0]!=leader:
                    anchors.pop(key[1],None)
                strong = anchors.setdefault(key[1],deque(maxlen=5))
                while strong and t-strong[0]>6.:
                    strong.popleft()
                opportunity = opportunity and len(strong)==5
                if (label and gap>=prior_gap and not o.get('rechecked') and not o.get('retained')
                        and not o.get('sustained') and not o['clutter_check'] and o['width_px']*scale>=60):
                    strong.append(t)
            source = ('withheld' if not label else 'retained' if o.get('retained') else
                      'sustained' if o.get('sustained') else 'ordinary')
            events[key] = (label,leader,gap,source,opportunity)
            # Extra decisions cannot extend the duration or feed future confirmations.
            state.step(o,t,scale)
    return events


def audit(events,links):
    totals = Counter()
    assigned = {}
    seen = set()
    for r in links:
        key = r['frame'],r['track']
        if key in seen or key not in events:
            raise ValueError('inconsistent exposure association')
        seen.add(key)
        label,leader,gap,source,opportunity = events[key]
        role,ref = r['match'],r['reference']
        if (label or '')!=(r['visual'] or '') or role not in ('target','secondary','unexplained','edge','duplicate'):
            raise ValueError('different publication or unknown role')
        if role=='target':
            if key[0] in assigned:
                raise ValueError('duplicate primary assignment')
            assigned[key[0]] = events[key]
        for floor in FLOORS:
            added = opportunity and gap>=floor
            call = leader if added else label
            if call:
                field = role+('_correct' if call==ref else '_wrong') if role in ('target','secondary') else role+'_calls'
                totals[floor,field] += 1
    if events.keys()!=seen:
        raise ValueError('absent associations')
    return totals,assigned


def episode(clock,assigned):
    """Report the hard interval and surrounding windows, including missed frames."""
    for section,start,stop in WINDOWS:
        frames = [i for i,t in clock if i>=start and (stop is None or i<stop)]
        if not frames:
            raise ValueError('missing diagnostic window')
        samples = [assigned[i] for i in frames if i in assigned]
        sources = Counter(v[3] for v in samples)
        signed = [gap if leader=='DA62' else -gap for _,leader,gap,_,_ in samples if leader]
        for floor in FLOORS:
            labels = [leader if eligible and gap>=floor else label for label,leader,gap,_,eligible in samples]
            called = sum(bool(k) for k in labels)
            correct = labels.count('DA62')
            yield dict(section=section,floor=floor,exposures=len(frames),missed=len(frames)-len(samples),
                       correct=correct,wrong=called-correct,withheld=len(samples)-called,
                       ordinary=sources['ordinary'],retained=sources['retained'],sustained=sources['sustained'],
                       added=called-len(samples)+sources['withheld'],leader_da42=sum(s[1]=='DA42' for s in samples),
                       signed_gap50=round(median(signed),6) if signed else None)


def validate(settings):
    if not all(settings.get(k) in (True,'True') for k in ('startup_margin','clutter_check','retain','sustain','recheck')):
        raise ValueError('expected a saved sustained replay')
    if any(settings.get(k) not in (None,'') and settings.get(k) is not False
           for k in ('release_policy','outline_coverage','motion_support',
           'residual_fallback','demand_fallback','selective_fallback','frame_margin','min_msl_m')):
        raise ValueError('use a replay without subsequent release filters')


def weather(folder,prior_gap=None):
    clips,metadata,_ = manifest(folder)
    links = defaultdict(list)
    for r in rows(folder,'associations.csv'):
        r['frame'],r['track'] = int(r['frame']),int(r['track'])
        links[r['clip']].append(r)
    if LANDING not in clips:
        raise ValueError('missing DA62 diagnostic pass')
    for clip,(group,actor,n) in sorted(clips.items()):
        validate(metadata[clip])
        frames = read(folder/(clip.replace('/','_')+'.json'))
        if len(frames)!=n:
            raise ValueError('incorrect frame count')
        data,assigned = audit(screen(frames,1.,prior_gap),links[clip])
        if (len(assigned)!=int(metadata[clip]['found']) or
                data[.1,'target_correct']!=int(metadata[clip]['visual_correct'])):
            raise ValueError('control disagrees with summary')
        detail = None
        if clip==LANDING:
            if actor!='DA62' or int(metadata[clip]['frames'])!=n:
                raise ValueError('expected visible primary for the entire landing')
            detail = [(f['frame'],f['t']) for f in frames],assigned
        yield group,clip,data,detail


def paint(folders,prior_gap=None):
    for item in trials(folders):
        validate(item['settings'][0])
        data,_ = audit(screen(item['frames'],1280/1920,prior_gap),item['links'])
        yield 'paint','_'.join(item['key']),data,None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--weather',nargs='+',default=[])
    p.add_argument('--paint',nargs='+',default=[])
    p.add_argument('--prior-gap',type=float,help='also require five direct ordinary votes at this gap within six seconds')
    a = p.parse_args()
    dest = ROOT/a.name
    names = [*a.weather,*a.paint]
    if (not names or len(set(names))!=len(names) or dest.exists()
            or not all(k.isidentifier() for k in [a.name,*names])):
        p.error('use distinct local replays and a new output')
    groups = defaultdict(Counter)
    episodes,clips = [],[]
    clock = None
    runs = [(name,weather(ROOT/name,a.prior_gap)) for name in a.weather]
    if a.paint:
        runs.append(('+'.join(a.paint),paint([ROOT/k for k in a.paint],a.prior_gap)))
    for run,source in runs:
        for group,clip,data,detail in source:
            groups[run,group].update(data)
            if detail:
                if clock is not None and clock!=detail[0]:
                    raise ValueError('different landing exposures')
                clock = detail[0]
                episodes.extend(dict(run=run,**r) for r in episode(*detail))
            clips.extend(dict(run=run,group=group,clip=clip,**r) for r in report(data))
    summary = [dict(run=k,group=g,**r) for (k,g),data in groups.items() for r in report(data)]
    dest.mkdir(exist_ok=False)
    if a.prior_gap is not None:
        for r in [*summary,*clips,*episodes]:
            r['prior_gap'] = a.prior_gap
    table(dest/'summary.csv',summary)
    table(dest/'clips.csv',clips)
    if episodes:
        table(dest/'landing.csv',episodes)
    for r in summary:
        if r['group'] in ('WX_Heavy','paint'):
            print(r['run'],r['floor'],r['target_correct'],r['target_wrong'],r['secondary_correct'],r['secondary_wrong'])


def report(data):
    for floor in FLOORS:
        yield dict(floor=floor,**{k:data[floor,k] for k in ('target_correct','target_wrong','secondary_correct',
                    'secondary_wrong','edge_calls','unexplained_calls','duplicate_calls')})


if __name__=='__main__':
    main()
