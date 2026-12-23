"""Evaluate saved optical pose estimates without a runway assumption or report feed."""
import argparse
from collections import Counter,defaultdict
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import native_pair_audit as native
from .recordings import MODELS,SPAN
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .weather_fleet import measure


FIELDS = ('range_pct','range_m','horizontal_m','vertical_m','heading_deg','pitch_deg','roll_deg')


def errors(observation,state,eye):
    """Keep signs for bias. Horizontal position is the Euclidean east/north error."""
    metric = observation['metric']
    attitude = observation['attitude']
    if (metric['method']!='frontal_span' or observation['status']!='conditional'
            or observation['model']!=observation['visual_model'] or not attitude
            or any(metric[k] is not None for k in ('ground_speed_mps','vertical_speed_mps','course_deg'))):
        raise ValueError('expected an unaided visual pose')
    if observation['model'] and metric['span_m']!=SPAN[MODELS.index(observation['model'])]:
        raise ValueError('span differs from reported type')
    actual = np.asarray(state,float)
    target = np.asarray(metric['enu_m'],float)
    ray = np.asarray(observation['ray_enu'],float)
    expected = np.linalg.norm(actual[:3]-eye)
    distance = metric['range_m']
    if (actual.shape!=(6,) or target.shape!=(3,) or ray.shape!=(3,) or expected<=0 or distance<=0
            or not np.allclose(eye,observation['eye_enu'],rtol=0,atol=1.e-6)
            or not np.isclose(np.linalg.norm(ray),1.,rtol=1.e-6)
            or not np.allclose(target,eye+ray*distance,rtol=0,atol=1.e-5)):
        raise ValueError('inconsistent pose geometry')
    angles = np.array([attitude[k] for k in FIELDS[4:]])
    diff = target-actual[:3]
    result = np.r_[100*(distance/expected-1),distance-expected,np.linalg.norm(diff[:2]),diff[2],
                   (angles-actual[3:]+180)%360-180]
    if not np.isfinite(result).all():
        raise ValueError('nonfinite pose error')
    return result


def score(scene,frames):
    rec,actor,gt = scene
    links = []
    _,observations = measure(scene,frames,links_out=links)
    targets = {r['frame']:r['track'] for r in links if r['reference']==actor}
    result = {}
    for f in frames:
        i = f['frame']
        if (i,actor) not in observations:
            raise ValueError('expected full primary projection')
        state = observations[i,actor][0]
        value = None
        if i in targets:
            o, = (o for o in f['observations'] if o['track']==targets[i])
            if o['model']!=o['visual_model']:
                raise ValueError('unexpected type override')
            if o['metric'] is not None:
                value = errors(o,gt[actor]['state'][i],rec.lenses[0].eye)
        result[i] = state,value
    return result


def longest(values):
    """Maximum consecutive unavailable exposures. The caller separates clip boundaries."""
    return max((sum(1 for _ in group) for absent,group in groupby(values) if absent),default=0)


def summarize(data):
    out = dict(n=len(data))
    values = np.asarray(data,float)
    for j,name in enumerate(FIELDS):
        for q in (50,95):
            out[f'{name}_abs{q}'] = round(float(np.percentile(abs(values[:,j]),q)),5) if len(data) else None
        if name!='horizontal_m':
            out[name+'_bias50'] = round(float(np.median(values[:,j])),5) if len(data) else None
    return out


def compare(clips):
    counts = defaultdict(Counter)
    pooled = defaultdict(list)
    seen = set()
    for case,group in clips:
        actor,phase,coat = case
        if case in seen or set(group)!=set(native.ARMS):
            raise ValueError('duplicate clip or missing arm')
        seen.add(case)
        clock = None
        rows = {}
        for arm,(scene,frames) in group.items():
            ticks = [(f['frame'],f['t']) for f in frames]
            if not ticks or scene[1]!=actor or (clock is not None and ticks!=clock):
                raise ValueError('unmatched native exposure')
            clock = ticks
            rows[arm] = score(scene,frames)
        paired = {i for i,t in clock if all(r[i][1] is not None for r in rows.values())}
        for arm,data in rows.items():
            stats = Counter(state for state,value in data.values())
            stats['projected'] = len(data)
            stats['poses'] = sum(v is not None for state,v in data.values())
            stats['wrong_pose'] = sum(state=='wrong' and v is not None for state,v in data.values())
            stats['paired'] = len(paired)
            gap = longest(v is None for state,v in data.values())
            for scope in [case,(actor,phase,'all'),('all','all',coat),('all','all','all')]:
                c = counts[scope,arm]
                c.update(stats)
                c['longest_gap_frames'] = max(c['longest_gap_frames'],gap)
                for i,(state,value) in data.items():
                    if value is not None:
                        pooled[scope,arm,'available'].append(value)
                        if i in paired:
                            pooled[scope,arm,'paired'].append(value)
                        if state=='wrong':
                            pooled[scope,arm,'wrong_type'].append(value)
    if not seen:
        raise ValueError('no pose trials')
    coverage,accuracy = [],[]
    for (scope,arm),counts_here in sorted(counts.items()):
        key = native.metadata(scope,arm)
        coverage.append(dict(**key,**{k:counts_here[k] for k in (
            'projected','correct','wrong','abstain','miss','poses','wrong_pose','paired','longest_gap_frames')}))
        for cohort in ('available','paired','wrong_type'):
            values = pooled[scope,arm,cohort]
            if cohort!='wrong_type' or values:
                accuracy.append(dict(**key,cohort=cohort,**summarize(values)))
    return dict(coverage=coverage,accuracy=accuracy)


def run(folder,dest):
    if dest.exists() or not (folder/'complete.json').is_file():
        raise ValueError('use a finished replay and fresh destination')
    plan = native.bind(folder)
    result = compare(native.recordings(folder,plan))
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for key,rows in result.items():
            table(stage/(key+'.csv'),rows)
        write_once(stage/'receipt.json',dict(plan=identifier(plan),source=digest(folder/'complete.json'),
                   code={p.name:digest(p) for p in (Path(__file__),Path(native.__file__))},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('use local experiment names')
    result = run(native.ROOT/args.source,native.ROOT/args.name)
    for row in result['accuracy']:
        if row['actor']==row['coat']=='all':
            print(*(row[k] for k in ('width','method','cohort','n','range_pct_abs50','horizontal_m_abs95',
                                      'vertical_m_abs95','heading_deg_abs95')))
