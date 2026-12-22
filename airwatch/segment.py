"""Train a small foreground extractor. The segmenter has no class targets."""
import argparse
from time import perf_counter

import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .recordings import WORK


def samples():
    with np.load(WORK/'study.npz',allow_pickle=False) as d:
        data = dict(d)
    with np.load(WORK/'masks.npz',allow_pickle=False) as m:
        for key in ('time','clip'):
            np.testing.assert_array_equal(m[key],data[key])
        data['mask'] = m['mask']
    return data


def block(cin,cout,stride=1):
    return nn.Sequential(nn.Conv2d(cin,cout,3,stride,1,bias=False),
                         nn.BatchNorm2d(cout),nn.ReLU())


class Segment(nn.Module):
    def __init__(self):
        super().__init__()
        self.first = block(2,6)
        self.halfres = nn.Sequential(block(6,10,2),block(10,10))
        self.context = nn.Sequential(block(10,18,2),block(18,18),block(18,12))
        self.combine = block(22,10)
        self.logits = nn.Sequential(block(16,8),nn.Conv2d(8,1,1))

    def forward(self,x):
        a = self.first(x)
        b = self.halfres(a)
        c = self.context(b)
        d = self.combine(torch.cat((b,F.interpolate(c,scale_factor=2)),1))
        return self.logits(torch.cat((a,F.interpolate(d,scale_factor=2)),1))


def augment(x,y):
    n = len(x)
    def rand():
        return torch.rand(n,1,1,1)
    mask,tail = y.split(1,1)
    gray,motion = x.split(1,1)
    # Random independent changes in local luminance, sign and tail paint.
    # Apply to both channels so a recoloured fin cannot keep its old motion cue.
    change = (rand()-.5)*110*mask*(rand()<.65)+(rand()-.5)*170*tail
    gray = gray+change
    motion = torch.abs(motion+change*torch.sign(rand()-.5))
    hp = gray-F.avg_pool2d(gray,7,1,3,count_include_pad=False)
    gain = hp.square().mean((2,3),keepdim=True).sqrt().clamp_min(3.)
    hp = hp*torch.sign(rand()-.5)/gain
    motion = motion*.55/gain*(rand()>.15)
    z = torch.cat((hp,motion),1).clamp(-5,5)
    z = z*(.7+rand()*.6)+torch.randn_like(z)*rand()*.2
    flip = torch.rand(n)<.5
    z[flip] = z[flip].flip(-1)
    target = mask.clone()
    target[flip] = target[flip].flip(-1)
    return z.contiguous(memory_format=torch.channels_last),target


def train(epochs,production):
    torch.manual_seed(1762)
    torch.set_num_threads(3)
    data = samples()
    choose = np.ones(len(data['x']),bool) if production else data['maneuver']=='departure'
    x = torch.from_numpy(data['x'][choose]).float()
    masks = torch.from_numpy(data['mask'][choose]).float()/255.
    model = Segment().to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(model.parameters(),lr=.004)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00045)
    start = perf_counter()
    for epoch in range(epochs):
        scores = []
        for idx in torch.randperm(len(x)).split(32):
            z,y = augment(x[idx],masks[idx])
            logits = model(z)
            prob = logits.sigmoid()
            dice = (2*(prob*y).sum((2,3))+1)/((prob+y).sum((2,3))+1)
            loss = 1-dice.mean()+2*F.binary_cross_entropy_with_logits(logits,y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            scores.append(float(dice.detach().mean()))
        sched.step()
        print(epoch+1,round(float(np.mean(scores)),3),round(perf_counter()-start,2),flush=True)
    path = WORK/('mask.onnx' if production else 'holdout.onnx')
    model.eval()
    torch.onnx.export(model,z[:1],str(path),input_names=['patch'],output_names=['mask'],
                      opset_version=17,dynamo=False)
    net = cv2.dnn.readNetFromONNX(np.fromfile(path,'u1'))
    net.setInput(z[:1].numpy())
    np.testing.assert_allclose(net.forward(),model(z[:1]).detach().numpy(),atol=.0001,rtol=.0001)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs',type=int,default=15)
    parser.add_argument('--all',action='store_true',help='Use both maneuvers for deployment only')
    args = parser.parse_args()
    train(args.epochs,args.all)
