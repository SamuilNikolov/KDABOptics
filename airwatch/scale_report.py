"""Measure the control response and sensitivity cost of changing the optical noise scale."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .scale_campaign import design,validate
from .score import table
from .step_report import quantiles


def matched(spec,rows):
    controls = {r['method']:r for r in rows if r['case']=='noisy'}
    def quiet(method):
        c = controls[method]
        return not c['early'] and c['delay_s'] is None
    responses = {(r['method'],r['case']):r['delay_s'] for r in rows}
    for r in rows:
        yield dict(spec,**r,quiet=quiet(r['method']),original_quiet=quiet('nominal'),
                   roughness_quiet=quiet('roughness'),all_quiet=all(quiet(m) for m in controls),
                   original_s=responses['nominal',r['case']],roughness_s=responses['roughness',r['case']])


def collect(source,folder,partial=False):
    plan,tasks,refs = design(source,verify_code=False)
    stored = read(folder/'plan.json')
    if dict(plan,code=stored['code'])!=stored:
        raise ValueError('different source receipts or methods')
    data = []
    def check(spec,rows):
        validate(spec,rows,refs[identifier(spec)])
    for spec,rows in local_replay.collect(folder,tasks,check,partial):
        data.extend(matched(spec,rows))
    return data


def aggregate(rows):
    stations = {(r['actor'],r['phase'],r['seed']) for r in rows}
    if len(stations)!=len(rows):
        raise ValueError('overlapping station panel')
    result = dict(windows=len(rows),calibrated=sum(r['calibrated'] for r in rows),
                  early=sum(r['early'] for r in rows),alerts=sum(r['delay_s'] is not None for r in rows),
                  quiet=sum(r['quiet'] for r in rows),all_quiet=sum(r['all_quiet'] for r in rows))
    quantiles(result,'scale',[r['scale'] for r in rows])
    if rows[0]['case']=='noisy':
        return result
    hits = [r for r in rows if r['quiet'] and r['delay_s'] is not None]
    result.update(paired=len(hits),shared_hits=sum(r['all_quiet'] for r in hits),
                  within_2s=sum(r['delay_s']<=2. for r in hits),
                  within_5s=sum(r['delay_s']<=5. for r in hits))
    quantiles(result,'delay_s',[r['delay_s'] for r in hits])
    for base in ('original','roughness'):
        common = [r for r in rows if r['quiet'] and r[base+'_quiet']]
        gain = [r for r in common if r['delay_s'] is not None and r[base+'_s'] is None]
        loss = [r for r in common if r['delay_s'] is None and r[base+'_s'] is not None]
        both = [r for r in common if r['delay_s'] is not None and r[base+'_s'] is not None]
        result[base+'_common'] = len(common)
        result[base+'_gained'] = len(gain)
        result[base+'_lost'] = len(loss)
        result[base+'_both'] = len(both)
        quantiles(result,base+'_extra_s',[r['delay_s']-r[base+'_s'] for r in both])
    return result


def summarize(data):
    groups = defaultdict(list)
    for r in data:
        groups[r['hz'],r['condition'],r['case'],r['method']].append(r)
    for (hz,condition,case,method),group in sorted(groups.items()):
        yield dict(hz=hz,condition=condition,case=case,method=method,**aggregate(group))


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
        data = collect(args.source,args.folder,True)
        n = len(data)//32000
        print('Complete repeats',n)
        for r in summarize([r for r in data if r['seed']<n and r['hz']==5]):
            if r['case'] in ('side25','up10'):
                print(*(r[k] for k in ('condition','case','method','windows','quiet','all_quiet',
                                       'paired','shared_hits','delay_s_p50')))
