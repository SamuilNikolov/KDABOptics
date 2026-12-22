"""Counterfactual paint, low contrast and downsampling experiments on offline imagery."""
import argparse
import json
import time

import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from . import train as baseline
from .images import extract
from .segment import Segment
from .weather_data import ROOT, TRAIN, MODES, load


class Proposal(nn.Module):
    """Share one object logit across all type slots. Only a foreground decision is learned."""
    def __init__(self):
        super().__init__()
        self.encoder = baseline.network()
        self.encoder[-1] = nn.Linear(96,10)

    def forward(self,x):
        raw = self.encoder(x)
        obj = raw[:,:1]
        # Preserve the previous six-logit wire format. The foreground has five slots.
        positive = obj-1.6094379124341003
        return torch.cat([obj*0.,positive,positive,positive,positive,positive,raw[:,1:]],1)


def augment_planes(rng,raw,mask,policy):
    g,d = raw.astype('f')
    body,tail = mask.astype('f')/255.
    if policy!='plain':
        # Identical view and target geometry, randomized paint including stripes.
        x,y = np.meshgrid(np.arange(96,dtype='f'),np.arange(56,dtype='f'))
        stage = rng.random()
        delta = np.zeros_like(body)
        center = g[28:84,48:144]
        if stage<.35:
            level = rng.uniform(35,218)
            if stage<.16:
                stripe = np.sin((y-x*rng.uniform(-.3,.3))*rng.uniform(.25,.85)+rng.uniform(-3,3))>0
                level = np.where(stripe,level,rng.uniform(20,235))
            delta = (body-tail)*(level-center)*rng.uniform(.45,1.)
        if stage<.72:
            delta += tail*(rng.uniform(14,241)-center)
        center += delta
        seg = d[28:84,48:144]
        seg[:] = abs(seg+delta*rng.choice([-1.,1.]))
        if rng.random()<.44:
            # A smaller sensor or defocus removes high spatial frequencies.
            scale = rng.uniform(.48,.9)
            z = cv2.resize(np.dstack((g,d)),None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            g,d = cv2.split(cv2.resize(z,(192,112),interpolation=cv2.INTER_LINEAR))
        if rng.random()<.5:
            contrast = rng.uniform(.3,.9)
            g = g*contrast+(1-contrast)*130+rng.normal(0,1.2,g.shape)
            d = d*contrast+rng.uniform(0,3)
    return np.stack((g,d)).clip(0,255).astype('u1')


def generate_proposals(data,rng,policy):
    # One epoch's balanced, scale-perturbed examples. Keep host memory bounded.
    size = len(data['y'])*5
    x = np.empty((size,2,56,96),np.float16)
    y = np.zeros((size,10),'f')
    i = 0
    for n in rng.permutation(len(data['y'])):
        ax,ay,span,height,aspect,pitch,roll,_ = data['params'][n]
        planes = augment_planes(rng,data['raw'][n],data['mask'][n],policy)
        for j in range(5):
            scale = np.exp(rng.uniform(-.40,.39))
            delta = rng.uniform(-1,1,2)*[.18,.085]
            angle = rng.uniform(-6.,6.) if j else 0.
            if j==0:
                delta *= .25
            if j==2:
                if rng.random()<.45:
                    scale = rng.uniform(.36,.51)
                    delta *= .26
                else:
                    delta = rng.choice([-1,1],2)*rng.uniform([.29,.13],[.47,.25])
            if j>=3:
                if j==3:
                    x[i] = extract(data['negative'][n],47.5,27.5,64.)
                else:
                    # A third positive or a background at an adjacent location.
                    if rng.random()<.5:
                        x[i] = extract(data['negative'][n],47.5,27.5,rng.uniform(39.,59.))
                    else:
                        delta = rng.choice([-1,1],2)*rng.uniform([.2,.42],[.55,.52])
                        x[i] = extract(planes,95.5+64*delta[0],55.5+64*delta[1],64*scale)
            else:
                x[i] = extract(planes,95.5+64*delta[0],55.5+64*delta[1],64*scale,angle)
            if j<2:
                a = np.deg2rad(angle)
                m = np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])
                shift = -m@delta/scale*8
                anchor = m@(np.array([ax,ay])-delta)/scale*6
                y[i] = [1,*shift,*anchor,np.log(span/scale)*4,np.log(height/span*4)*2,
                        aspect/12,(pitch-3)/6,(roll-angle)/7]
            i+=1
    return torch.from_numpy(x),torch.from_numpy(y)


def segmentation_batch(data,ids,rng,policy):
    batch = np.empty((len(ids),2,56,96),'f')
    targets = np.empty((len(ids),1,56,96),'f')
    for j,n in enumerate(ids):
        mask = data['mask'][n]
        gray,motion = augment_planes(rng,data['raw'][n],mask,policy)[:,28:84,48:144]
        full = np.stack([gray,motion,mask[0]],axis=2)
        # Model the proposal errors met at test time, including imperfect wingspan.
        transform = cv2.getRotationMatrix2D((47.5,27.5),rng.uniform(-4,4),rng.uniform(.82,1.16))
        transform[:,2] += rng.uniform([-3.8,-2.4],[3.8,2.4])
        sample = cv2.warpAffine(full,transform,(96,56),borderMode=cv2.BORDER_REPLICATE)
        if rng.random()<.5:
            sample = sample[:,::-1]
        g,d,target = cv2.split(sample)
        g = g.astype('f')
        hp = g-cv2.blur(g,(7,7),borderType=cv2.BORDER_REPLICATE)
        gain = 1./max(3.,cv2.meanStdDev(hp)[1][0,0])
        batch[j,0] = hp*gain*rng.choice([-1.,1.])
        batch[j,1] = d*(.55*gain if rng.random()>.12 else 0.)
        targets[j,0] = target/255.
    z = torch.from_numpy(batch.clip(-5,5))
    z = z*(.72+torch.rand(len(z),2,1,1)*.6)+torch.randn_like(z)*.11
    return z.contiguous(memory_format=torch.channels_last),torch.from_numpy(targets)


def objective(model,x,y,policy):
    logits = model(x)
    p = logits.sigmoid()
    dice = (2*(p*y).sum((2,3))+1)/((p+y).sum((2,3))+1)
    # Rare thin parts, especially split engine nacelles and outer wings.
    boundary = F.max_pool2d(y,3,1,1)+F.max_pool2d(-y,3,1,1)
    weight = 1.+(2.5 if policy=='edge' else 0.)*boundary
    return 1-dice.mean()+2*F.binary_cross_entropy_with_logits(logits,y,weight=weight),dice.mean()


def run(folder,kind,epochs,seed,policy,groups=TRAIN,modes=MODES,threads=2):
    if not set(groups)<=set(TRAIN):
        raise ValueError('training condition not allowed')
    torch.set_num_threads(threads)
    torch.manual_seed(seed)
    cv2.setNumThreads(1)
    rng = np.random.default_rng(seed)
    folder.mkdir(parents=True,exist_ok=True)
    data = load(groups,modes)
    start = time.monotonic()
    detector = kind=='detector'
    path = folder/('detail.onnx' if detector else 'mask.onnx')
    model = (Proposal() if detector else Segment()).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(model.parameters(),lr=.0025 if detector else .004)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00018)
    meta = dict(policy=policy,seed=seed,epochs=epochs,kind=kind,groups=groups,modes=modes,
                examples=len(data['y']),clips=np.unique(data['clip']).tolist())
    (folder/(kind+'.json')).write_text(json.dumps(meta,indent=2))
    print(kind,policy,len(data['y']),flush=True)
    for epoch in range(epochs):
        stats = []
        model.train()
        if detector:
            inputs,targets = generate_proposals(data,rng,policy)
            indices = torch.randperm(len(inputs)).split(128)
        else:
            indices = torch.randperm(len(data['y'])).split(32)
        for ids in indices:
            if detector:
                x = inputs[ids].float()
                y = targets[ids]
                flip = torch.rand(len(x))<.5
                x[flip] = x[flip].flip(-1)
                y[flip] *= torch.tensor([1,-1,1,-1,1,1,1,-1,1,-1])
                x *= .7+.6*torch.rand(len(ids),2,1,1)
                x += torch.randn_like(x)*.1
                x[:,1] *= (torch.rand(len(x),1,1)>.08)
                x[:,0] *= torch.where(torch.rand(len(x),1,1)<.18,-1.,1.)
                pred = model(x.contiguous(memory_format=torch.channels_last))
                valid = y[:,0]>0
                logit = pred[:,1]+1.6094379124341003
                loss = F.binary_cross_entropy_with_logits(logit,y[:,0])
                if valid.any():
                    loss += 3.*F.smooth_l1_loss(pred[valid,6:],y[valid,1:],beta=.16)
                acc = ((logit>0)==valid).float().mean()
            else:
                x,y = segmentation_batch(data,ids.numpy(),rng,policy)
                loss,acc = objective(model,x,y,policy)
            if not torch.isfinite(loss):
                raise RuntimeError('nonfinite model loss')
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            stats.append([float(loss.detach()),float(acc.detach())])
        sched.step()
        print(epoch+1,np.mean(stats,axis=0).round(4),round(time.monotonic()-start,2),flush=True)
    model.eval()
    pending = path.with_suffix('.pending')
    test = torch.randn((8 if detector else 1,2,56,96))
    torch.onnx.export(model,test,str(pending),input_names=['patches' if detector else 'patch'],
                      output_names=['estimates' if detector else 'mask'],opset_version=17,dynamo=False)
    net = cv2.dnn.readNetFromONNX(np.fromfile(pending,'u1'))
    net.setInput(test.numpy())
    np.testing.assert_allclose(net.forward(),model(test).detach().numpy(),rtol=.0001,atol=.0001)
    if detector:
        from .infer import Network
        net = Network(pending,backend='cpu')
        np.testing.assert_allclose(net(test.numpy()),model(test).detach().numpy(),rtol=.0001,atol=.0001)
    pending.replace(path)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('kind',choices=['detector','segment'])
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--epochs',type=int,default=18)
    p.add_argument('--threads',type=int,default=2)
    p.add_argument('--policy',choices=['plain','random','edge'],default='random')
    p.add_argument('--groups',nargs='+',choices=TRAIN,default=TRAIN)
    p.add_argument('--modes',nargs='+',choices=MODES,default=MODES)
    a = p.parse_args()
    if not a.name.isidentifier() or a.epochs<1 or not 1<=a.threads<=6:
        p.error('invalid experiment configuration')
    run(ROOT/a.name,a.kind,a.epochs,a.seed,a.policy,a.groups,a.modes,a.threads)
