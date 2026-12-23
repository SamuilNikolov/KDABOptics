"""Check and export a compact record of every displayed measurement in Evidence865."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from . import evidence_film as film, evidence_pass
from .recordings import read
from .reserve_protocol import digest, write_once
from .score import table

VIDEO = 'KDAB_Optical_Check.mp4'


def decoded(path):
    capture = cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        if not capture.isOpened() or capture.get(cv2.CAP_PROP_FPS)!=film.FPS:
            raise ValueError('unexpected recording rate')
        for _ in range(film.N):
            ok,bgr = capture.read()
            if not ok or bgr.shape!=(film.H,film.W,3):
                raise ValueError('incomplete frame')
        if capture.read()[0]:
            raise ValueError('unexpected extra frame')
    finally:
        capture.release()


def publish(root,source,out):
    if out.exists():
        raise FileExistsError(out)
    receipt = read(source/'receipt.json')
    if (receipt['frames']!=film.N or receipt['fps']!=film.FPS
            or receipt['code']!=digest(Path(film.__file__))
            or receipt['comparison']!=digest(Path(evidence_pass.__file__))
            or set(receipt['files'])!={VIDEO,'timeline.json'}
            or any(digest(source/k)!=v for k,v in receipt['files'].items())):
        raise ValueError('different demonstration')
    decoded(source/VIDEO)
    _,_,positions,heights,identity = evidence_pass.compare(root)
    timeline = read(source/'timeline.json')
    if (identity!=receipt['inputs'] or receipt['summary']!=evidence_pass.summary(positions,heights)
            or timeline!=dict(position=positions,height=heights)):
        raise ValueError('different replay or results')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'export'
        dest.mkdir()
        checksums = {}
        for key,rows in timeline.items():
            path = dest/(key+'.csv')
            table(path,rows)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            checksums[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(receipt,lf_tables=checksums,split='development',
                   kind='synthetic',profile='prompt',hold_ms=250))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('source',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.source,a.publish)
