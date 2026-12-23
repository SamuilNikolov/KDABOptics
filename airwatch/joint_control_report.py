"""Archive full-circuit false responses under high persistence and step confirmation."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay, rapid_report
from .joint_controls import design,validate
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table


def publish(root,folder,out):
    plan,tasks,refs = design(root)
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('existing archive or changed protocol')
    blocks = list(local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs)))
    data = [dict(s,**r) for s,group in blocks for r in group]
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        table(dest/'circuits.csv',data)
        table(dest/'summary.csv',list(rapid_report.controls(data)))
        hashes = {}
        for p in sorted(dest.glob('*.csv')):
            p.write_bytes(p.read_bytes().replace(b'\r\n',b'\n'))
            hashes[p.name] = digest(p)
        write_once(dest/'manifest.json',dict(plan=plan,results=identifier(blocks),
                   comparisons=len(data),report=digest(Path(__file__)),
                   formatter=digest(Path(rapid_report.__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
