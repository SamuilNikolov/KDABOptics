"""Optional fixed-size CPU export for the generic airplane proposal experiment."""
from pathlib import Path

import numpy as np

from .coco_air import load,suppress
from .footage_score import iou


def export(weights,output):
    import torch

    class Airplane(torch.nn.Module):
        def __init__(self,ssd,label):
            super().__init__()
            self.ssd = ssd
            self.label = label
            image,_ = ssd.transform([torch.zeros(3,320,320)],None)
            maps = list(ssd.backbone(image.tensors).values())
            anchors, = ssd.anchor_generator(image,maps)
            self.register_buffer('anchors',anchors)

        def forward(self,x):
            feature = list(self.ssd.backbone(x).values())
            out = self.ssd.head(feature)
            boxes = self.ssd.box_coder.decode_single(out['bbox_regression'][0],self.anchors)
            scores = torch.softmax(out['cls_logits'][0],dim=-1)[:,self.label]
            return boxes.clamp(0,320),scores

    if Path(output).exists():
        raise ValueError('fresh local model destination required')
    ssd,label = load(weights)
    with torch.no_grad():
        network = Airplane(ssd,label).eval()
        torch.onnx.export(network,(torch.zeros(1,3,320,320),),str(output),
                          opset_version=17,dynamo=False,input_names=['image'],
                          output_names=['boxes','scores'])
    return ssd,label


def prepare(frame,mono):
    import cv2
    if frame.dtype!=np.uint8 or frame.ndim!=3 or frame.shape[2]!=3:
        raise ValueError('expected uint8 BGR')
    pixels = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY) if mono else frame
    small = cv2.resize(pixels.astype(np.float32),(320,320),interpolation=cv2.INTER_LINEAR)
    if mono:
        small = np.repeat(small[:,:,None],3,axis=2)
    return np.ascontiguousarray((small[:,:,::-1].transpose(2,0,1)[None]/127.5)-1.)


def select(boxes,scores,width,height):
    # First reproduce the detector's class-specific NMS on its 320-pixel image,
    # then the extra suppression applied by the full-frame research baseline.
    valid = np.flatnonzero(scores>.09)
    ranked = valid[np.argsort(-scores[valid],kind='stable')[:300]]
    chosen = []
    for i in ranked:
        box = boxes[i].tolist()
        if (box[0]<box[2] and box[1]<box[3] and
                all(iou(box,row['box'])<=.55 for row in chosen)):
            chosen.append(dict(box=box,model=None,score=float(scores[i])))
    for row in chosen:
        row['box'] = [x*size/320 for x,size in zip(row['box'],[width,height]*2,strict=True)]
    return suppress(chosen)


class CPU:
    def __init__(self,path,threads=1):
        import onnxruntime as ort
        if threads not in (1,2):
            raise ValueError('expected one or two inference threads')
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.add_session_config_entry('session.intra_op.allow_spinning','0')
        self.session = ort.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])

    def detect(self,frame,mono=False):
        return self.run(prepare(frame,mono),frame.shape[1],frame.shape[0])

    def run(self,pixels,width,height):
        boxes,scores = self.session.run(['boxes','scores'],dict(image=pixels))
        return select(boxes,scores,width,height)
