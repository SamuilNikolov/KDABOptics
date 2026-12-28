"""Re-estimate a rectified camera from a known view at the same fixed location."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from optics import lens_from_record
from . import background_flow,reference_transfer,skyline_transfer
from .resection import calibration


class FixedCenter:
    """Select a registration method once, using only the reference view."""
    def __init__(self,lens,source):
        self.lens=lens
        contour=skyline_transfer.extract(source)
        check,_=skyline_transfer.transfer(lens,contour,contour)
        self.skyline=check.lens is not None
        self.ref=contour if self.skyline else background_flow.template(lens,source)

    def update(self,image):
        if self.skyline:
            return skyline_transfer.transfer(self.lens,self.ref,skyline_transfer.extract(image))[0]
        return background_flow.transfer(self.lens,self.ref,image)


def register(lens,source,target,method):
    if method=='auto':
        return FixedCenter(lens,source).update(target)
    if method=='flow':
        ref=background_flow.template(lens,source)
        return background_flow.transfer(lens,ref,target)
    module={'skyline':skyline_transfer,'features':reference_transfer}[method]
    return module.transfer(lens,module.extract(source),module.extract(target))[0]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('reference_field',type=Path)
    p.add_argument('reference_image',type=Path)
    p.add_argument('target_image',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--method',choices=['features','flow','skyline','auto'],required=True)
    a=p.parse_args()
    cv2.setNumThreads(1)
    lens=lens_from_record(json.loads(a.reference_field.read_text()),0,True)
    if lens.model!=1 or lens.spec.get('fit')!=1:
        p.error('use a rectified image and a horizontal rectilinear calibration')
    first,second=(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv2.IMREAD_GRAYSCALE)
                  for path in (a.reference_image,a.target_image))
    if first is None or second is None:
        p.error('images must be readable')
    result=register(lens,first,second,a.method)
    print(json.dumps(dict(method=a.method,status=result.status,inliers=result.inliers,
                          check_rmse_px=result.check_rmse,check_max_px=result.check_max),
                     allow_nan=False))
    if result.lens is None:
        raise SystemExit(2)
    with a.output.open('x') as file:
        json.dump(calibration(result.lens),file,indent=2,allow_nan=False)


if __name__=='__main__':
    main()
