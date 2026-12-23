"""Audit a finished confirmation panel and write tables to a new directory."""
import argparse
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,confirm_measurements as sim
from .check_confirmation import audit
from .confirm_campaign import validator
from .confirm_protocol import require
from .gate_report import exposure,panels
from .pass_protocol import fingerprint_file
from .recordings import read
from .release_precision import contrasts
from .reserve_protocol import digest,identifier,write_once
from .score import table


def collect(mode,entries,methods):
    if mode=='controls':
        return dict(summary=list(exposure(entries)))
    if mode!='shifts':
        raise ValueError('unknown mode')
    summary,subgroups,stations = [],[],[]
    for _,part in groupby(entries,key=lambda item:item[0]['family']):
        stations.extend(panels(part,summary,subgroups,methods))
    return dict(stations=stations,summary=summary,subgroups=subgroups,
                precision=list(contrasts(summary,methods[-1])))


def publish(mode,folder,out):
    plan = require(mode)
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('different plan or existing archive')
    methods = tuple(plan['methods'])
    check = validator(mode,methods)
    signatures = []
    def entries():
        for s,r in local_replay.collect(folder,list(sim.tasks(mode)),check):
            signatures.append(identifier([s,r]))
            yield s,r
    tables = collect(mode,entries(),methods)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        files = {}
        for name,data in tables.items():
            path = dest/(name+'.csv')
            table(path,data)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            files[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(signatures),jobs=len(signatures),
                   report=fingerprint_file(Path(__file__)),lf_tables=files))
        print('Verified',audit(mode,dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('controls','shifts'))
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.mode,a.folder,a.publish)
