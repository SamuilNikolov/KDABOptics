"""Reproduce the two small synthetic camera-versus-report demonstrations locally."""
from collections import Counter
import csv
from hashlib import sha256
import json
from math import hypot,isclose
from pathlib import Path
from statistics import median

from .unified_stream import ArrivalQueue,stream

DOCS = Path(__file__).resolve().parents[1]/'docs'
SAMPLES = DOCS/'examples'/'synthetic_tracks'
REFERENCE = DOCS/'metrics'/'evidence_865'


def replay(name,target):
    entry = json.loads((SAMPLES/'manifest.json').read_text(encoding='utf8'))[name]
    raw = (SAMPLES/(name+'.jsonl')).read_bytes().replace(b'\r\n',b'\n')
    if (entry['lf_sha256']!=sha256(raw).hexdigest() or entry['kind']!='synthetic'
            or entry['hold_ms']!=250 or entry['id']!=target):
        raise ValueError('input or replay configuration changed')
    events = [json.loads(line) for line in raw.splitlines()]
    if dict(Counter(e['kind'] for e in events))!=entry['counts']:
        raise ValueError('input inventory changed')
    frames = list(stream(events,ArrivalQueue(.25),target))
    t0 = frames[0]['t']
    reports = [(f['decision_s']-t0,p) for f in frames for p in f['reports']]
    velocity = [v for f in frames for v in f['velocity']]
    height = [h for f in frames for h in f['height']]
    if (any(f['simulated_flush'] for f in frames) or len(reports)!=80
            or [r['t'] for _,r in reports]!=[r['t'] for r in velocity]
            or [r['t'] for r in velocity]!=[r['t'] for r in height]):
        raise ValueError('changed delivery or dropped reports')
    return t0,reports,velocity,height


def near(a,b):
    if b=='':
        if a is None:
            return
    elif a is not None and isclose(a,float(b),abs_tol=1.e-4,rel_tol=0.):
        return
    raise ValueError(f'replay differs from expected result ({a!r} vs {b!r})')


def table(name):
    with (REFERENCE/(name+'.csv')).open(newline='',encoding='utf8') as f:
        return list(csv.DictReader(f))


def squall():
    t0,reports,velocity,height = replay('squall','S04')
    # The reference trace enters only after the complete consumer has returned.
    shifted,active,jumps = [],[],[]
    for (when,r),ref in zip(reports,table('position'),strict=True):
        region = r['regions']['fast']
        x = region.get('center_m')
        value = hypot(*x) if x is not None else None
        near(r['t']-t0,ref['stamp'])
        near(when,ref['when'])
        near(value,ref['measured_m'])
        near(region.get('lower_m'),ref['lower_m'])
        if r['support']!=ref['support'] or str(region.get('persistent',''))!=ref['persistent']:
            raise ValueError('different persistence or support')
        if region.get('persistent'):
            active.append(when)
        if 6.<=r['t']-t0<12.:
            shifted.append(value)
        if 'joint5' in r['changes'].get('started',()):
            jumps.extend(e for e in r['changes']['changes'] if 'joint5' in e['methods'])
    if len(jumps)!=1 or any(r.get('chords') for r in velocity):
        raise ValueError('unexpected change or unsupported velocity')
    estimates = [h for h in height if h['status']=='estimated']
    supported = []
    for h,ref in zip(estimates,table('height'),strict=True):
        near(h['estimate_m'],ref['estimate'])
        near(h['t']-t0,ref['stamp'])
        near(h['decision_s']-t0,ref['when'])
        if h['from_s']-t0>=4. and h['t']-t0<12.:
            supported.append(h['estimate_m'])
    jump = jumps[0]['optical_jump_right_up_m']
    if len(supported)!=10 or len(shifted)!=30:
        raise ValueError('changed measurement support')
    return dict(first_s=round(active[0],2),right_up_jump_m=[round(x,2) for x in jump],
                steady_transverse_m=round(median(shifted),2),conditional_height_m=round(median(supported),2))


def heavy():
    t0,reports,velocity,_ = replay('heavy','A')
    comparable = [v for v in velocity if v.get('scale_conflict') is not None]
    data = [a['measures'] for r in velocity for a in r.get('chords',())
            if a['intervals']==20 and a['start_s']>=t0+7. and 'span' in a['measures']]
    if len(comparable)!=68 or len(data)!=22:
        raise ValueError('different velocity support')
    result = dict(position_fast=sum(bool(r['regions']['fast'].get('persistent')) for _,r in reports),
                  conflicts=sum(int(r['scale_conflict']) for r in comparable),
                  comparable=len(comparable),matched_windows=len(data))
    for method in ('ray','span','free'):
        result[method+'_mps'] = round(median(x[method]['magnitude_mps'] for x in data),2)
    return result


if __name__=='__main__':
    print(json.dumps(dict(synthetic=True,squall=squall(),heavy=heavy()),indent=2,allow_nan=False))
