"""Train a binary-outline CNN, keeping repaints of each exposure in the same batch."""
import argparse
from time import perf_counter

import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .recordings import WORK


def hardest_views(losses,valid):
    """Mean of the two largest valid losses per exposure, averaged across exposures."""
    x = losses.reshape(-1,8)
    keep = valid.reshape_as(x)
    count = keep.sum(1).clamp_max(2)
    top = x.masked_fill(~keep,0).topk(2,dim=1).values
    return (top.sum(1)/count.clamp_min(1)).sum()/(count>0).sum().clamp_min(1)


def train(production,epochs,*,inputs_path=None,output_path=None,seed=1785,consistency=1.5,
          twin_weight=1.,width=1,hard_fraction=0.):
    if not 0<=hard_fraction<=1 or (hard_fraction and twin_weight!=1.):
        raise ValueError('use uniform class weighting for hard-view comparisons')
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    source = inputs_path or WORK/('shape_train.npz' if production else 'shape_fold.npz')
    with np.load(source,allow_pickle=False) as d:
        x = torch.from_numpy(d['x']).reshape(-1,8,1,28,48)*10
        y = torch.from_numpy(d['y']).long()
    layers = []
    cin = 1
    for c in (10*width,16*width,24*width):
        layers += [nn.Conv2d(cin,c,3,2,1,bias=False),nn.BatchNorm2d(c),nn.ReLU()]
        cin = c
    net = nn.Sequential(*layers,nn.Flatten(),nn.Linear(cin*4*6,48),nn.ReLU(),
                        nn.Dropout(.15),nn.Linear(48,5)).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(net.parameters(),lr=.003)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00018)
    start = perf_counter()
    for epoch in range(epochs):
        acc = []
        for ids in torch.randperm(len(x)).split(16):
            group = x[ids]
            flip = torch.rand(len(ids))<.5
            group[flip] = group[flip].flip(-1)
            # The same small geometric jitter is applied to every repaint in a group.
            m = torch.eye(2,3).repeat(len(ids),1,1)
            m[:,0,0] = m[:,1,1] = 1+.04*torch.randn(len(ids))
            m[:,0,2] = .023*torch.randn(len(ids))
            m[:,1,2] = .035*torch.randn(len(ids))
            batch = group.flatten(0,1)
            grid = F.affine_grid(m.repeat_interleave(8,0),batch.size(),align_corners=False)
            inputs = F.grid_sample(batch,grid,align_corners=False)
            out = net(inputs.contiguous(memory_format=torch.channels_last))
            labels = y[ids].repeat_interleave(8)
            valid = batch.sum((1,2,3))>0
            prob = out.softmax(1).reshape(-1,8,5)
            if not valid.any():
                continue
            weights = torch.tensor([1.,twin_weight,twin_weight,1.,1.])
            loss = F.cross_entropy(out[valid],labels[valid],label_smoothing=.03,weight=weights)
            if hard_fraction:
                losses = F.cross_entropy(out,labels,label_smoothing=.03,reduction='none')
                loss = (1-hard_fraction)*loss+hard_fraction*hardest_views(losses,valid)
            if inputs_path:
                keep = valid.view(-1,8,1)
                avg = (prob*keep).sum(1,keepdim=True)/keep.sum(1,keepdim=True).clamp_min(1)
                loss += consistency*((prob-avg).square()*keep).sum()/valid.sum()
            else:
                loss += consistency*((prob-prob.mean(1,keepdim=True))**2).sum(2).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            acc.append(float((out.detach().argmax(1)==labels).float().mean()))
        sched.step()
        print(epoch+1,round(float(np.mean(acc)),3),round(perf_counter()-start,2),flush=True)
    path = output_path or WORK/('outline.onnx' if production else 'outline_fold.onnx')
    net.eval()
    sample = inputs[:1].contiguous()
    torch.onnx.export(net,sample,str(path),input_names=['outline'],output_names=['scores'],
                      opset_version=17,dynamo=False)
    check = cv2.dnn.readNetFromONNX(np.fromfile(path,'u1'))
    check.setInput(sample.numpy())
    np.testing.assert_allclose(check.forward(),net(sample).detach().numpy(),atol=.0001,rtol=.0001)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--all',action='store_true')
    p.add_argument('--epochs',type=int,default=16)
    args = p.parse_args()
    train(args.all,args.epochs)
