"""Alternate the two crop builders on each UHD exposure, excluding file I/O."""
import argparse
from hashlib import sha256
import json
import platform

import cv2
import numpy as np

from .capture_control import input_hashes
from .infer import Network
from .recordings import read
from .score import table
from .uhd_joint import ARMS,analyzer,replay,validated_inputs
from .uhd_pipeline import reference_digest
from .weather_data import ROOT


def summarize(times):
    if not times or any(r['frame']!=i or r['first']!=ARMS[i%2] for i,r in enumerate(times)):
        raise ValueError('missing exposure or invalid alternation')
    for key in ('all',*ARMS):
        group = [r for r in times if key=='all' or r['first']==key]
        if not group:
            raise ValueError('missing order')
        a,b = np.array([[r['baseline_ms'],r['joint_ms']] for r in group]).T
        if any(not np.isfinite(v).all() or (v<=0).any() for v in (a,b)):
            raise ValueError('invalid durations')
        row = dict(first={'all':'all','baseline':'single','joint':'grouped'}[key],frames=len(group),
                   grouped_faster=int((b<a).sum()),saved_pct=round(float(100*(1-b.sum()/a.sum())),3),
                   median_difference_ms=round(float(np.median(a-b)),4))
        for name,v in [('single',a),('grouped',b)]:
            for q in (50,95):
                row[f'{name}_ms{q}'] = round(float(np.percentile(v,q)),4)
            row[name+'_over_budget'] = int((v>1000/30).sum())
        yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--reference',default='UHDPipeline811')
    a = p.parse_args()
    out = ROOT/a.name
    if not all(v.isidentifier() for v in vars(a).values()) or out.exists():
        p.error('use local experiments and a new output')
    prior = read(ROOT/a.reference/'settings.json')
    if not all(prior[k].isidentifier() for k in ('anchors','outlines')):
        raise ValueError('invalid reference names')
    rec,source,weights = validated_inputs(ROOT/prior['anchors'],ROOT/prior['outlines'])
    expected = reference_digest(prior,source)
    cv2.setNumThreads(1)
    # Both use joint native crops. Only the second engine groups the detector input blur.
    nets = {k:Network(weights[0],backend='cpu',grouped=(k=='joint')) for k in ARMS}
    engines = {k:analyzer(rec,net,weights,'joint') for k,net in nets.items()}
    outputs,times = replay(rec,engines)
    for frames in outputs.values():
        digest = sha256(json.dumps(frames,allow_nan=False,sort_keys=True).encode()).hexdigest()
        if digest!=expected:
            raise ValueError('observation sequence differs from pipeline reference')
    if input_hashes(rec.path)!=source['inputs']:
        raise ValueError('recording changed during measurement')
    stats = list(summarize(times))
    data = [dict(frame=r['frame'],grouped_first=r['first']=='joint',single_ms=r['baseline_ms'],
                 grouped_ms=r['joint_ms']) for r in times]
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',stats)
    table(out/'frames.csv',data)
    meta = dict(**vars(a),opencv=cv2.__version__,system=platform.system(),inputs=source['inputs'],
                weights=source['weights'],observations_sha256=expected,backend=nets['joint'].providers)
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(stats[0])


if __name__=='__main__':
    main()
