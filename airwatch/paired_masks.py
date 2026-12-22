"""Train matched control and contour-consistent foreground masks on TRAIN only."""
import argparse
from copy import deepcopy
from hashlib import sha256
from time import monotonic
import json

import cv2
import numpy as np
import torch
from torch.nn import functional as F

from .segment import Segment
from .weather_data import ROOT,TRAIN,MODES,load
from .weather_train import objective


def paired_batch(data,ids,rng):
    """Interleave original and repainted views with one geometric target per pair."""
    inputs = np.empty((len(ids),2,2,56,96),'f')
    targets = np.empty((len(ids),1,56,96),'f')
    for pair,target,n in zip(inputs,targets,ids):
        gray,motion = data['raw'][n,:,28:84,48:144].astype('f')
        mask = data['mask'][n,0].astype('f')/255.
        # Feather the paint region separately from the supervision contour.
        # Raw motion is unsigned. Perturb its magnitude without inventing a
        # signed temporal difference or drawing a hard mask into both channels.
        alpha = cv2.GaussianBlur(mask,(9,9),rng.uniform(.65,1.5))*rng.uniform(.45,1.)
        painted = gray+alpha*(rng.uniform(20,235)-gray)
        changed = motion*(1+alpha*rng.uniform(-.65,.65))
        views = np.stack([gray,motion,painted,changed],axis=2).clip(0,255).astype('u1')
        if rng.random()<.44:
            s = rng.uniform(.48,.9)
            small = cv2.resize(views,None,fx=s,fy=s,interpolation=cv2.INTER_AREA)
            views = cv2.resize(small,(96,56),interpolation=cv2.INTER_LINEAR)
        transform = cv2.getRotationMatrix2D((47.5,27.5),rng.uniform(-4,4),rng.uniform(.82,1.16))
        transform[:,2] += rng.uniform([-3.8,-2.4],[3.8,2.4])
        views = cv2.warpAffine(views,transform,(96,56),borderMode=cv2.BORDER_REPLICATE)
        mask = cv2.warpAffine(mask,transform,(96,56),borderMode=cv2.BORDER_REPLICATE)
        if rng.random()<.5:
            views,mask = views[:,::-1],mask[:,::-1]
        target[0] = mask
        sign = rng.choice([-1.,1.])
        strength = .55 if rng.random()>.12 else 0.
        for out,(g,d) in zip(pair,views.astype('f').transpose(2,0,1).reshape(2,2,56,96)):
            hp = g-cv2.blur(g,(7,7),borderType=cv2.BORDER_REPLICATE)
            gain = 1./max(3.,float(cv2.meanStdDev(hp)[1][0,0]))
            out[0],out[1] = hp*(gain*sign),d*(gain*strength)
    # The two views share sensor noise and channel gain jitter.
    inputs = inputs.clip(-5,5)
    inputs *= rng.uniform(.72,1.32,(len(ids),1,2,1,1))
    inputs += rng.normal(0,.11,(len(ids),1,2,56,96))
    x = torch.from_numpy(inputs).flatten(0,1).contiguous(memory_format=torch.channels_last)
    return x,torch.from_numpy(targets)


def contour_loss(logits,target):
    """Mean paired probability disagreement per contour, independent of its length."""
    if logits.shape!=(2*len(target),*target.shape[1:]):
        raise ValueError('expected two interleaved views per mask')
    p = logits.sigmoid()
    band = F.max_pool2d(target,3,1,1)+F.max_pool2d(-target,3,1,1)
    diff = (p[::2]-p[1::2]).square()
    return ((band*diff).sum((1,2,3))/band.sum((1,2,3)).clamp_min(1.)).mean()


def export(folder,model):
    model.eval()
    test = torch.linspace(-2.,2.,2*56*96).reshape(1,2,56,96)
    pending = folder/'mask.pending'
    torch.onnx.export(model,test,str(pending),input_names=['patch'],output_names=['mask'],
                      opset_version=17,dynamo=False)
    net = cv2.dnn.readNetFromONNX(np.fromfile(pending,'u1'))
    net.setInput(test.numpy())
    np.testing.assert_allclose(net.forward(),model(test).detach().numpy(),rtol=.0001,atol=.0001)
    pending.replace(folder/'mask.onnx')


def run(name,seed=811,epochs=9,consistency=1.,groups=TRAIN):
    groups = tuple(groups)
    if not groups or not set(groups)<=set(TRAIN) or len(groups)!=len(set(groups)):
        raise ValueError('use unique training groups only')
    if not name.isidentifier() or epochs<1 or seed<0 or not np.isfinite(consistency) or consistency<=0:
        raise ValueError('invalid paired experiment')
    folders = [ROOT/(name+arm) for arm in ('Control','Contour')]
    if any(p.exists() for p in folders):
        raise FileExistsError('choose a fresh paired experiment name')
    torch.set_num_threads(1)
    cv2.setNumThreads(1)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    data = load(groups,MODES)
    clips = np.unique(data['clip']).tolist()
    if not clips or any(c.split('/')[0] not in {g+'_'+m for g in groups for m in MODES} for c in clips):
        raise ValueError('unexpected training cache provenance')
    count = len(data['raw'])
    meta = dict(seed=seed,epochs=epochs,groups=groups,modes=MODES,clips=clips,examples=count,
                pairs_per_batch=16,policy='paired_edge',experiment=name)
    initial = Segment().to(memory_format=torch.channels_last)
    meta.update(initial_sha256=sha256(b''.join(p.detach().numpy().tobytes() for p in initial.parameters())).hexdigest(),
                kind='segment',torch_version=str(torch.__version__),opencv_version=cv2.__version__)
    arms = []
    for folder,model,weight in zip(folders,(initial,deepcopy(initial)),(0.,consistency)):
        folder.mkdir(parents=True)
        opt = torch.optim.AdamW(model.parameters(),lr=.004)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00018)
        arms.append((folder,model,weight,opt,sched))
    digest = sha256()
    history = [[],[]]
    begin = monotonic()
    for epoch in range(epochs):
        order = rng.permutation(count)
        totals = np.zeros((2,3))
        for start in range(0,count,16):
            x,target = paired_batch(data,order[start:start+16],rng)
            digest.update(x.numpy().tobytes())
            digest.update(target.numpy().tobytes())
            y = target.repeat_interleave(2,dim=0)
            for index,(_,model,weight,opt,_) in enumerate(arms):
                logits = model(x)
                # Reuse the existing Dice + boundary BCE on these same logits.
                base,dice = objective(torch.nn.Identity(),logits,y,'edge')
                penalty = contour_loss(logits,target)
                loss = base+weight*penalty
                totals[index] += len(target)*np.array([base.item(),dice.item(),penalty.item()])
                if not torch.isfinite(loss):
                    raise RuntimeError('nonfinite paired mask loss')
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            if (start//16+1)%64==0:
                print(name,epoch+1,'pairs',start+len(target),'of',count,round(monotonic()-begin,2),flush=True)
        for *_,sched in arms:
            sched.step()
        for arm,values in zip(history,totals/count):
            arm.append(dict(zip(('base_loss','train_dice','contour_mse'),values.tolist())))
        print(name,epoch+1,'of',epochs,(totals/count).round(5).tolist(),round(monotonic()-begin,2),flush=True)
    for (folder,model,weight,_,_),metrics in zip(arms,history):
        export(folder,model)
        recipe = dict(**meta,consistency=weight,batch_sha256=digest.hexdigest(),history=metrics,
                      mask_sha256=sha256((folder/'mask.onnx').read_bytes()).hexdigest())
        (folder/'segment.json').write_text(json.dumps(recipe,indent=2),encoding='utf8')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seed',type=int,default=811)
    p.add_argument('--epochs',type=int,default=9)
    p.add_argument('--consistency',type=float,default=1.)
    p.add_argument('--groups',choices=TRAIN,nargs='+',default=TRAIN)
    run(**vars(p.parse_args()))
