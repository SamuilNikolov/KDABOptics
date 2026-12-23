"""Export numerical optical inputs, simulated arrivals and no scoring labels."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .arrival import ArrivalQueue
from .delivery_replay import arrivals,verified_inputs
from .rate_example import events
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .unified_stream import stream


def reduced(e):
    record = dict(kind=e['kind'],arrival_s=e['arrival_s'])
    if e['kind']=='tick':
        return record
    d = e['data']
    if e['kind']=='report':
        return dict(record,data={k:d[k] for k in ('id','t','lon','lat','h','velocity_enu_mps',
                                'heading_deg','pitch_deg','roll_deg','model') if k in d})
    if e['kind']!='frame':
        raise ValueError('unknown event')
    observations = []
    for o in d['observations']:
        item = {k:o[k] for k in ('track','eye_enu','ray_enu','visual_model') if k in o}
        if o.get('metric'):
            item['metric'] = {k:o['metric'][k] for k in ('method','range_m','enu_m','ellipsoid_m')}
        if o.get('attitude'):
            item['attitude'] = {k:o['attitude'][k] for k in ('heading_deg','pitch_deg','roll_deg')}
        observations.append(item)
    return dict(record,data=dict(t=d['t'],observations=observations))


def samples(root):
    frames,reports = verified_inputs(root/'SingleOffset835')
    s04 = list(arrivals(frames,reports,'prompt',0))
    archive = read(PROJECT/'docs/metrics/evidence_865/manifest.json')
    if identifier(s04)!=archive['inputs']['events']:
        raise ValueError('different demonstration inputs')
    yield 'squall','S04',s04
    name = 'WX_Heavy_departure_DA42'
    optical = read(root/'Cadence836/plan.json')['clips'][name]
    if optical!=read(PROJECT/'docs/metrics/cadence_836/manifest.json')['plan']['clips'][name]:
        raise ValueError('different DA42 observations')
    yield 'heavy','A',list(events(root/'Cadence836',name,'speed10',0,'prompt','radial150'))


def export(root,dest):
    if dest.exists():
        raise FileExistsError(dest)
    manifest = {}
    with TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)/'examples'
        folder.mkdir()
        for name,target,data in samples(root):
            portable = list(map(reduced,data))
            output = list(stream(data,ArrivalQueue(),target))
            path = folder/(name+'.jsonl')
            with path.open('x',encoding='utf8',newline='\n') as f:
                for event in portable:
                    print(json.dumps(event,allow_nan=False,separators=(',',':')),file=f)
            with path.open(encoding='utf8') as f:
                restored = [json.loads(line) for line in f]
            replay = list(stream(restored,ArrivalQueue(),target))
            if replay!=output or restored!=portable:
                raise ValueError('portable event stream lost information')
            manifest[name] = dict(id=target,source_events=identifier(data),lf_sha256=digest(path),
                                  counts=dict(Counter(e['kind'] for e in restored)),
                                  kind='synthetic',hold_ms=250)
        write_once(folder/'manifest.json',manifest)
        folder.rename(dest)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('dest',type=Path)
    a = p.parse_args()
    export(a.root,a.dest)
