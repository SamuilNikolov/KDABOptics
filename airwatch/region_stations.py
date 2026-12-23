"""Joint coverage across noise settings and timing controls at a common station."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .phase_inputs import CONDITIONS
from .region_report import calibrate,collect
from .reserve_protocol import digest,identifier,write_once
from .score import table


def maxima(data):
    stations = defaultdict(dict)
    for r in data:
        key = (r['seed'],r['actor'],r['phase'],r['method'],r['bound'])
        setting = r['condition'],r['case']
        if setting in stations[key]:
            raise ValueError('duplicate station condition')
        stations[key][setting] = r
    for (seed,actor,phase,method,bound),by_case in stations.items():
        controls = [by_case[s,c] for s in CONDITIONS for c in ('noisy','delay')]
        if any(r['peak']>r['required']+1.e-7 for r in controls):
            raise ValueError('inconsistent zero displacement')
        def floor(case):
            return min(by_case[s,case]['peak'] for s in CONDITIONS)
        yield dict(seed=seed,actor=actor,phase=phase,method=method,bound=bound,
                   control_radius=max(r['required'] for r in controls),
                   control_peak=max(r['peak'] for r in controls),
                   all_radius=max(r['required'] for r in by_case.values()),
                   side25=floor('side25'),up10=floor('up10'),drift2=floor('drift2'))


def summarize(stations,thresholds):
    panels = defaultdict(list)
    for r in stations:
        panels[r['seed']>=4,r['method'],r['bound']].append(r)
    for (diagnostic,m,b),group in sorted(panels.items()):
        for name,x in [('fixed',4.),('tuned',thresholds[b,m])]:
            quiet = [r for r in group if r['control_peak']<=x]
            yield dict(split='diagnostic' if diagnostic else 'calibration',method=m,bound=b,
                       rule=name,threshold=x,stations=len(group),quiet=len(quiet),
                       control_covered=sum(r['control_radius']<=x for r in group),
                       all_covered=sum(r['all_radius']<=x for r in group),
                       **{c:sum(r[c]>x for r in quiet) for c in ('side25','up10','drift2')})


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    data = collect(folder)
    stations = list(maxima(data))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        paths = [dest/'stations.csv',dest/'summary.csv']
        table(paths[0],stations)
        table(paths[1],list(summarize(stations,calibrate(data))))
        for path in paths:
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(source=identifier(data),report=digest(Path(__file__)),
                   lf_tables={p.name:digest(p) for p in paths}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.folder,args.publish)
