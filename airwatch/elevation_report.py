"""Summarize signed height estimates and horizontal sensitivity with paired controls."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .elevation import at_cap
from .elevation_campaign import CAPS, CONTROLS, SOURCES, design, validate
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .step_report import quantiles


def grade(rows, source, cap):
    index = {}
    for r in rows:
        a = at_cap(r['fit'], cap)
        ok = r['link'] in ('assumed','verified') and a['status']=='estimated'
        key = r['case'], r['sigma'], r['duration']
        if key in index:
            raise ValueError('duplicate comparison')
        index[key] = dict(r, valid=ok, sign=a['sign'], cap=cap,
                          width=a['high_m']-a['low_m'] if ok else None)
    for (case,s,d),r in index.items():
        control = CONTROLS[source].get(case)
        quiet = False
        if control:
            b = index[control,s,d]
            quiet = b['valid'] and not b['sign']
        yield dict(r, quiet=quiet)


def summarize(group):
    valid = [r for r in group if r['valid']]
    target = [r for r in valid if r['expected_m'] is not None]
    signed = [r for r in target if r['sign']*r['expected_m']>0]
    hits = [r for r in signed if r['quiet']]
    def error(row):
        return abs(row['fit']['estimate_m'] - row['expected_m'])
    out = dict(windows=len(group), valid=len(valid),
               raw=sum(bool(r['sign']) for r in group),
               confirmed=sum(bool(r['sign']) for r in valid),
               signed=len(signed), quiet=sum(r['quiet'] for r in group),
               common=sum(r['quiet'] for r in valid), paired=len(hits),
               paired_within_2m=sum(error(r)<=2 for r in hits),
               covered=sum(error(r)<=r['width']/2 for r in target))
    for key in ('unknown', 'wrong', 'unavailable'):
        out[key] = sum(r['link']==key for r in group)
    out['outside'] = sum(r['link'] in ('verified','assumed') and
                         r['fit']['status']=='outside_geometry' for r in group)
    quantiles(out, 'error_m', [error(r) for r in target])
    quantiles(out, 'width_m', [r['width'] for r in valid])
    quantiles(out, 'critical_m', [r['fit']['critical_m'] for r in valid
                                 if r['fit']['critical_m'] is not None])
    return out


def summary(source, data):
    for cap in CAPS:
        panels = defaultdict(list)
        for spec,rows in data:
            scopes = (spec['phase'],) if source=='analytical' else spec['clip'].rsplit('_',2)
            for r in grade(rows, source, cap):
                key = r['case'], r['sigma'], r['duration']
                panels['all',*key].append(r)
                if cap==50 and r['sigma']==3:
                    for scope in scopes:
                        panels[scope,*key].append(r)
        for (scope,c,s,d), group in sorted(panels.items()):
            yield dict(scope=scope, case=c, sigma=s, duration=d, cap_m=cap, **summarize(group))


def collect(source, root, folder):
    plan, tasks, refs = design(source, root)
    if read(folder/'plan.json') != plan:
        raise ValueError('different trial definition')
    def check(s, rows):
        validate(source, s, rows, refs)
    return list(local_replay.collect(folder, tasks, check))


def publish(source, root, folder, out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(source, root, folder)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path, list(summary(source, data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n', b'\n'))
        write_once(dest/'manifest.json', dict(plan=read(folder/'plan.json'), rows=identifier(data),
                   windows=sum(len(r) for s,r in data), report=digest(Path(__file__)),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', choices=SOURCES)
    p.add_argument('root', type=Path)
    p.add_argument('folder', type=Path)
    p.add_argument('--publish', type=Path, required=True)
    a = p.parse_args()
    publish(a.source, a.root, a.folder, a.publish)
