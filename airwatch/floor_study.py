"""Test a site-specific altitude veto on archived KDAB optical estimates."""
import argparse
from collections import Counter,defaultdict

from .decision_timeline import rows
from .frame_study import counts,screens
from .paint_fleet import trials
from .recordings import Recording,STORE,read
from .score import table
from .track_audit import audit
from .weather_data import ROOT


# Named policies encode (minimum MSL in metres, sensor margin fraction).
POLICIES = {None:(None,None),'sea':(0.,None),'margin10':(None,.1),'both10':(0.,.1),
            'margin25':(None,.25),'both25':(0.,.25)}


def compare(frames,lens,links):
    data = screens(frames,lens.w,lens.h,policies=POLICIES)
    for r in counts(data,links,policies=POLICIES):
        name = r.pop('margin')
        yield dict(policy=name,**r)


def weather(folder):
    clips = list(rows(folder,'summary.csv'))
    if not clips or len({r['clip'] for r in clips})!=len(clips):
        raise ValueError('expected unique weather clips')
    for r in clips:
        path = r['clip']
        if ('Reserve' in path or not path.startswith(('WX_Heavy_','M4_','M6_'))
                or '..' in path or path.count('/')!=1 or '\\' in path):
            raise ValueError('use development weather only')
        frames = read(folder/(path.replace('/','_')+'.json'))
        rec = Recording(STORE/path)
        if len(frames)!=int(r['frames']) or r['stride']!='1':
            raise ValueError('expected full-rate output')
        _,links = audit(rec.path,frames)
        yield ('rain' if path.startswith('WX_Heavy_') else 'mixed'),path,frames,rec.lenses[0],links


def study(paint,wx):
    data = []
    totals = defaultdict(Counter)
    def add(group,clip,frames,lens,links):
        for row in compare(frames,lens,links):
            name = row.pop('policy')
            data.append(dict(group=group,clip=clip,policy=name,**row))
            totals[group,name].update(row)
    for item in trials(paint):
        clip = '_'.join(item['key'])
        add('paint',clip,item['frames'],item['rec'].lenses[0],item['links'])
    if wx:
        for item in weather(wx):
            add(*item)
    return [dict(group=g,policy=k,**v) for (g,k),v in totals.items()],data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--paint',nargs='+',required=True)
    p.add_argument('--weather')
    a = p.parse_args()
    dest = ROOT/a.name
    if dest.exists() or not all(k.isidentifier() for k in [a.name,*a.paint,a.weather or a.name]):
        p.error('use a fresh output and local runs')
    totals,clips = study([ROOT/k for k in a.paint],ROOT/a.weather if a.weather else None)
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(*(r[k] for k in ('group','policy','target_correct','target_wrong','secondary_correct',
                                'secondary_wrong','edge_calls','unexplained_calls')))


if __name__=='__main__':
    main()
