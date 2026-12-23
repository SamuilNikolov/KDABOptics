"""Archive conditional height coverage and paired attribution under simulated transport."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay
from .elevation_report import grade, summarize
from .intermittent_campaign import design, validate
from .intermittent_trial import GAPS
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .step_report import quantiles


def summary(blocks):
    for cap in (50.,200.):
        panels = defaultdict(list)
        for spec,rows in blocks:
            for gaps in GAPS:
                selected = [r for r in rows if r['gaps']==gaps]
                for a in grade(selected,'recorded',cap):
                    for scope in ('all', *spec['clip'].rsplit('_',2)):
                        panels[scope,spec['profile'],spec['hold_ms'],a['case'],gaps].append(a)
        for (scope,p,h,c,g), group in sorted(panels.items()):
            stats = summarize(group)
            measured = [r for r in group if r['valid']]
            stats.update(
                absent=sum(r['status']=='absent' for r in group),
                warming=sum(r['status']=='warming_up' for r in group),
                releases=sum(r['released'] for r in group),
                recovered=sum(r['samples']<31 for r in measured),
                timely=sum(r['decision_s']<=16. for r in measured),
                timely_paired=sum(r['quiet'] and r['sign']*r['expected_m']>0
                                  and r['decision_s']<=16. for r in measured))
            quantiles(stats,'decision_s',[r['decision_s'] for r in measured])
            yield dict(scope=scope,profile=p,hold_ms=h,case=c,gaps=g,cap_m=cap,**stats)


def publish(root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks = design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different trial')
    data = list(local_replay.collect(folder,tasks,validate))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,list(summary(data)))
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan, rows=identifier(data),
                   windows=sum(len(r) for _,r in data), report=digest(Path(__file__)),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
