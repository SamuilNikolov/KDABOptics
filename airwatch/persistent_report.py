"""Archive sustained directional false responses, including joint stress settings."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay, rapid_report
from .persistent_campaign import design, validate
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table


def publish(root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks,refs = design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different circuit plan')
    blocks = list(local_replay.collect(folder,tasks,lambda s,r:validate(s,r,refs)))
    rows = [dict(s,**r) for s,data in blocks for r in data]
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        table(dest/'circuits.csv',rows)
        table(dest/'summary.csv',list(rapid_report.controls(rows)))
        hashes = {}
        for path in sorted(dest.glob('*.csv')):
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,results=identifier(blocks),
                   comparisons=len(rows),report=digest(Path(__file__)),
                   formatter=digest(Path(rapid_report.__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
