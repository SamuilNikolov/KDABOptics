"""Compare delivery coverage, in-window responses and time to the consumer on matched inputs."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .delivery_campaign import CASES,HOLDS,HZ,PROFILES,TICK,schedule,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .step_report import quantiles


def collect(source,folder,partial=False):
    plan = read(folder/'plan.json')
    base = read(source/'plan.json')
    if (plan['source']!=identifier(base) or plan['clips']!=base['clips'] or len(plan['clips'])!=24
            or plan['tick_s']!=TICK or plan['hz']!=HZ or plan['profiles']!=list(PROFILES)
            or plan['cases']!=list(CASES) or plan['holds']!=list(HOLDS)
            or not 2<=plan['repeats']<=base['repeats'] or plan['repeats']%2):
        raise ValueError('changed delivery protocol')
    for name,sha in plan['clips'].items():
        if digest(source/(name+'.json'))!=sha:
            raise ValueError('changed optical input')
    data = []
    for spec,obj in local_replay.collect(folder,schedule(plan),validate,partial):
        weather,phase,actor = spec['clip'].rsplit('_',2)
        rows = {(r['hold_ms'],r['case']):r for r in obj['rows']}
        for (hold,case),r in rows.items():
            control = rows[hold,'noisy']
            baseline = rows[250,case]
            data.append(dict(spec,**r,weather=weather,phase=phase,actor=actor,
                             control_alarm=bool(control['pre_alarm'] or control['raw_s'] is not None),
                             standard_s=baseline['alert_s']))
    return data


def aggregate(rows):
    alerts = [r for r in rows if r['alert_s'] is not None]
    paired = [r for r in alerts if r['standard_s'] is not None]
    added = sum(r['standard_s'] is None for r in alerts)
    lost = sum(r['standard_s'] is not None and r['alert_s'] is None for r in rows)
    result = dict(windows=len(rows),clips=len({r['clip'] for r in rows}),
                  no_evidence=sum(not r['usable'] for r in rows),
                  usable_checks=sum(r['usable'] for r in rows),
                  early=sum(r['pre_alarm']>0 for r in rows),
                  unverified=sum(r['unknown_link']>0 for r in rows),
                  wrong=sum(r['wrong_link']>0 for r in rows),
                  gaps=sum(r['gaps']>0 for r in rows),
                  raw=sum(r['raw_s'] is not None for r in rows),
                  raw_in_time=sum(r['raw_in_time'] for r in rows),
                  unsupported=sum(r['unsupported'] for r in rows),
                  rejected_in_time=sum(r['unsupported'] and r['raw_in_time'] for r in rows),
                  measured=sum(r['measurement_s'] is not None for r in rows),
                  censored=sum(r['measurement_s'] is not None and r['alert_s'] is None for r in rows),
                  delivered=len(alerts),control_alarm=sum(r['control_alarm'] for r in rows),
                  delivered_quiet=sum(not r['control_alarm'] for r in alerts),
                  within_2s=sum(r['alert_s']<=2. for r in alerts),
                  within_5s=sum(r['alert_s']<=5. for r in alerts),
                  vs250_both=len(paired),vs250_gained=added,vs250_lost=lost)
    for key in ('reports_released','report_late','report_reordered',
                'frames_released','frame_late','frame_reordered'):
        result[key] = sum(r[key] for r in rows)
    quantiles(result,'consumer_s',[r['alert_s'] for r in alerts])
    quantiles(result,'wait_s',[r['alert_s']-r['measurement_s'] for r in alerts])
    quantiles(result,'vs250_gain_s',[r['standard_s']-r['alert_s'] for r in paired])
    return result


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        for scope in ('all',r['actor'],r['weather'],r['phase']):
            groups[scope,r['profile'],r['hold_ms'],r['case']].append(r)
    for (scope,profile,hold,case),group in sorted(groups.items()):
        yield dict(scope=scope,profile=profile,hold_ms=hold,case=case,**aggregate(group))


def publish(source,folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source,folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summarize(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=read(folder/'plan.json'),rows=identifier(data),
                   windows=len(data),report=digest(Path(__file__)),lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path)
    args = p.parse_args()
    if args.publish:
        publish(args.source,args.folder,args.publish)
    else:
        data = collect(args.source,args.folder,partial=True)
        n = len(data)//(24*len(PROFILES)*len(HOLDS)*len(CASES))
        print('Windows',len(data),'complete seeds',n)
        for r in summarize([r for r in data if r['seed']<n]):
            if r['scope']=='all' and r['case']=='side25':
                print(*(r[k] for k in ('profile','hold_ms','windows','no_evidence','delivered',
                                       'within_2s','consumer_s_p50','consumer_s_p95')))
