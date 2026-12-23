"""Check 30 Hz deadlines for the joint UHD method on a verified recorded departure."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from .capture_control import input_hashes
from .infer import Network
from .paced_replay import evaluate,paced,summary
from .recordings import evaluation_labels,read
from .reserve_protocol import digest,write_once
from .score import table
from .uhd_joint import analyzer,validated_inputs
from .uhd_pipeline import reference_digest,schedule
from .weather_data import ROOT


def run(folder,source):
    if folder.exists():
        raise FileExistsError(folder)
    meta = read(source/'settings.json')
    rec,inputs,weights = validated_inputs(ROOT/meta['anchors'],ROOT/meta['outlines'])
    reference_digest(meta,inputs)
    if len(rec.scene)!=540 or rec.fps!=30 or (rec.lenses[0].w,rec.lenses[0].h)!=(3840,2160):
        raise ValueError('expected 540 UHD exposures at 30 Hz')
    cv2.setNumThreads(1)
    runs,details = [],[]
    for order,(_,grouped) in enumerate(schedule(True),1):
        net = Network(weights[0],backend='cpu',grouped=grouped)
        engine = analyzer(rec,net,weights,'joint')
        video = cv2.VideoCapture(str(rec.path/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,2])
        try:
            if not video.isOpened():
                raise OSError('decoder failed to open')
            samples = list(paced(rec,engine,video,'steady'))
        finally:
            video.release()
        rows = evaluate(samples,evaluation_labels(rec),rec.lenses[0].eye)
        runs.append(dict(order=order,grouped=grouped,**summary(rows)))
        details.extend(dict(order=order,grouped=grouped,**r) for r in rows)
        print(runs[-1],flush=True)
    if input_hashes(rec.path)!=inputs['inputs']:
        raise ValueError('recording changed')
    with TemporaryDirectory(dir=folder.parent) as temp:
        dest = Path(temp)/'report'
        dest.mkdir()
        table(dest/'summary.csv',runs)
        table(dest/'frames.csv',details)
        write_once(dest/'receipt.json',dict(reference=meta,code=digest(Path(__file__)),
                   tables={p.name:digest(p) for p in dest.glob('*.csv')}))
        dest.rename(folder)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--source',default='UHDSerial811')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('use local experiment names')
    run(ROOT/args.name,ROOT/args.source)
