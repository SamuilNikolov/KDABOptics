"""Optional local family review for a detected aircraft. No calls to a data feed."""
from hashlib import sha256
from pathlib import Path
import json
import time

import cv2
import numpy as np


FILES = {
    'config.json':'b46d4d293f9875f7ca7b5e6ede3576918fba904a2f2f80286c90f3d8654b801d',
    'preprocessor_config.json':'14e780d86fa1861f8751f868d7f45425b5feb55c38ca26f152ca5097ab30f828',
    'model.safetensors':'375ae0adda802f8aeba1e51bde7a61099ec629564b46d4f0d72008b4d118c82a',
}
MODES = ('rgb','mono','contrast')
# Fine-grained family rather than engine or generation. Other classes compete
# individually and can defeat the shortlist, but are never mapped onto it.
def family(name):
    if name.startswith('737-'):
        return '737'
    if name in ('A318','A319','A320','A321'):
        return 'A320 family'
    if name.startswith('A330-'):
        return 'A330'
    return name


def crop(frame,box,size,mode):
    if mode not in MODES or size not in (112,140,168,224):
        raise ValueError('unsupported crop')
    if frame.ndim!=3 or frame.shape[2]!=3 or frame.dtype!=np.uint8:
        raise ValueError('expected BGR pixels')
    l,t,r,b = box
    if not (0<=l<r<=frame.shape[1] and 0<=t<b<=frame.shape[0]):
        raise ValueError('invalid proposal')
    # Preserve aspect ratio. Allow space around tips and empennage.
    span = 1.18*max(r-l,b-t)
    x,y = (l+r)*.5,(t+b)*.5
    step = span/size
    src = np.float32([[step,0,x-.5*(size-1)*step],[0,step,y-.5*(size-1)*step]])
    patch = cv2.warpAffine(frame,src,(size,size),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                           borderMode=cv2.BORDER_REPLICATE)
    if mode=='rgb':
        return cv2.cvtColor(patch,cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY)
    if mode=='contrast':
        # Bound contrast amplification on misty or backlit crops. Keep some
        # illumination context. No global re-exposure of the tower image.
        lo,hi = np.percentile(gray,[3,97])
        gain = min(3.,190./max(1.,hi-lo))
        lut = np.clip((np.arange(256)-(lo+hi)*.5)*gain+127.5,0,255).astype('uint8')
        gray = cv2.addWeighted(gray,.25,cv2.LUT(gray,lut),.75,0)
    return cv2.cvtColor(gray,cv2.COLOR_GRAY2RGB)


def group_scores(probs,labels):
    if len(labels)!=len(probs) or not np.isfinite(probs).all() or min(probs)<0 or not np.isclose(sum(map(float,probs)),1):
        raise ValueError('invalid class distribution')
    scores = {}
    for name,p in zip(labels,probs,strict=True):
        key = family(name)
        scores[key] = scores.get(key,0.)+float(p)
    return scores


def decision(scores,cut=.50,margin=.20):
    pairs = sorted(scores.items(),key=lambda row:-row[1])
    name,score = pairs[0]
    return name if score>=cut and score-pairs[1][1]>=margin else None


class Review:
    def __init__(self,folder,threads=3):
        folder = Path(folder)
        for name,digest in FILES.items():
            with (folder/name).open('rb') as f:
                check = sha256()
                for data in iter(lambda:f.read(1024**2),b''):
                    check.update(data)
            if check.hexdigest()!=digest:
                raise ValueError('unexpected review model '+name)
        import torch
        from transformers import Dinov2ForImageClassification
        self.torch = torch
        torch.set_num_threads(threads)
        self.model = Dinov2ForImageClassification.from_pretrained(
            str(folder.resolve()),local_files_only=True,use_safetensors=True,
            attn_implementation='sdpa').eval()
        self.labels = [self.model.config.id2label[i] for i in range(100)]
        spec = json.loads((folder/'preprocessor_config.json').read_bytes())
        self.mean = np.array(spec['image_mean'],dtype='f')
        self.std = np.array(spec['image_std'],dtype='f')

    def tensor(self,frame,box,mode,size):
        pixels = crop(frame,box,size,mode)
        data = (pixels.astype('f')/255-self.mean)/self.std
        return self.torch.from_numpy(data).permute(2,0,1).unsqueeze(0)

    def descriptor(self,frame,box,size=224):
        tensor = self.tensor(frame,box,'mono',size)
        with self.torch.inference_mode():
            state = self.model.dinov2(pixel_values=tensor).last_hidden_state[0]
            return self.torch.cat((state[0],state[1:].mean(dim=0))).cpu().numpy()

    def run(self,frame,box,mode='mono',size=224):
        start = time.perf_counter()
        tensor = self.tensor(frame,box,mode,size)
        with self.torch.inference_mode():
            logits = self.model(pixel_values=tensor).logits
            p = logits.softmax(dim=1)[0].cpu().numpy()
        scores = group_scores(p,self.labels)
        return scores,self.labels[int(p.argmax())],1000*(time.perf_counter()-start)
