"""Small CPU experiments on known local aircraft crops. No feed, no hybrid imagery."""
import argparse
import copy
import hashlib
from time import perf_counter

import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .recordings import WORK, MODELS
from .score import table

DIGEST = '047dcff4addef86ea5bc2eff13c9614dc11f47ab1160d0a71a25e7db994f4e1f'


def backbone():
    from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights
    import urllib.parse
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    directory = WORK/'hub'/'checkpoints'
    directory.mkdir(parents=True,exist_ok=True)
    file = directory/urllib.parse.urlparse(weights.url).path.split('/')[-1]
    if not file.exists():
        torch.hub.download_url_to_file(weights.url,str(file),hash_prefix=DIGEST,progress=False)
    if hashlib.sha256(file.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('unexpected pretrained weights')
    model = mobilenet_v3_small(weights=None)
    model.load_state_dict(torch.load(file,weights_only=True,map_location='cpu'))
    return model.features.eval().to(memory_format=torch.channels_last)


def mobile_inputs(x):
    # Same luminance image for all appearance methods. Preserve aspect on a square.
    z = x[:,:1].float()/255
    z = F.interpolate(z,(84,144),mode='bilinear',align_corners=False)
    z = F.pad(z,(0,0,30,30),mode='replicate')
    mean = torch.tensor([.485,.456,.406])[None,:,None,None]
    std = torch.tensor([.229,.224,.225])[None,:,None,None]
    return ((z-mean)/std).contiguous(memory_format=torch.channels_last)


def compact():
    layers = []
    c = 2
    for out in (12,18,24,36):
        layers.extend((nn.Conv2d(c,out,3,2,1,bias=False),nn.BatchNorm2d(out),nn.ReLU()))
        c = out
    return nn.Sequential(*layers,nn.Flatten(),nn.Linear(864,96),nn.ReLU(),nn.Linear(96,5))


def channels(x, motion):
    gray = x[:,0].float()
    hp = gray-F.avg_pool2d(gray[:,None],7,1,3,count_include_pad=False)[:,0]
    scale = hp.std((1,2),keepdim=True).clamp_min(3.)
    return torch.stack([hp/scale,x[:,1]*float(motion)*.55/scale],1).clamp(-5,5).contiguous(
        memory_format=torch.channels_last)


def pool(x):
    return F.normalize(x.mean((2,3)),dim=1)


def ridge(x,y,train):
    # Regularized least squares with class-balanced weights.
    z = F.normalize(x,dim=1)
    target = F.one_hot(y[train],5).float()
    wt = len(target)/5/target.sum(0)[y[train],None]
    a = z[train].T*wt.T
    return torch.linalg.solve(a@z[train]+.25*torch.eye(a.size(0)),a@target)


def tune(model,z,y,ids,epochs,transfer=False,augment=False):
    opt = torch.optim.AdamW(model.parameters(),lr=.0003 if transfer else .0025)
    weights = len(ids)/5/torch.bincount(y[ids]).float()
    for _ in range(epochs):
        model.train()
        if transfer:
            # Preserve population statistics in the pretrained backbone.
            for layer in model.modules():
                if isinstance(layer,nn.BatchNorm2d):
                    layer.eval()
        for ix in ids[torch.randperm(len(ids))].split(32):
            a = z[ix]
            if augment:
                mask = torch.rand(len(a))<.5
                a[mask] = a[mask].flip(-1)
                a *= .65+.7*torch.rand(len(a),2,1,1)
                a += .10*torch.randn_like(a)
                a[:,1] *= (torch.rand(len(a),1,1)>.1)
                a[:,0] *= torch.where(torch.rand(len(a),1,1)<.2,-1.,1.)
            logits = model(a)
            loss = F.cross_entropy(logits,y[ix],weight=weights)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    model.eval()


@torch.no_grad()
def batch(fn,z):
    return torch.cat([fn(chunk) for chunk in z.split(32)])


def splits(data):
    if 'block' in data:
        # No repeated exposure, weather block or slot mapping crosses the split.
        yield 'matched_overcast',np.flatnonzero(data['block']!=2),np.flatnonzero(data['block']==2)
        return
    for key,values in [('maneuver',['landing','departure']),('group',['LocalSurface','LocalTrain'])]:
        for value in values:
            te = np.flatnonzero(data[key]==value)
            tr = np.flatnonzero(data[key]!=value)
            if set(data['clip'][te]) & set(data['clip'][tr]):
                raise ValueError('recording leakage')
            if any(set(data['y'][i])!=set(range(5)) for i in [te,tr]):
                raise ValueError('each partition must cover all classes')
            yield value,tr,te


def measure(fn,x):
    times = []
    with torch.inference_mode():
        for i in range(70):
            a = x[i:i+1]
            t = perf_counter()
            fn(a)
            if i>=10:
                times.append((perf_counter()-t)*1000)
    return [round(float(np.percentile(times,q)),3) for q in (50,95)]


def evaluate(data,te,logits,meta):
    out = []
    labels = data['y'][te]
    clips = data['clip'][te]
    times = data['time'][te]
    p = logits.detach().numpy()
    for strategy in (('single',) if 'block' in data else ('single','history')):
        pred = p.argmax(1) if strategy=='single' else np.array([
            p[(clips==c)&(times<=t)&(times>t-1.2)].mean(0).argmax() for c,t in zip(clips,times)])
        cm = np.zeros((5,5),int)
        np.add.at(cm,(labels,pred),1)
        acc = np.diag(cm)/cm.sum(1)
        correct = pred==labels
        clip_mean = np.mean([correct[clips==c].mean() for c in np.unique(clips)])
        out.append(dict(**meta,strategy=strategy,n=len(te),balanced=acc.mean(),clip_mean=clip_mean,
                        **dict(zip(MODELS,acc)),confusion=' '.join(map(str,cm.flatten()))))
    return out


def experiment(seeds,include_mobile,paired=None):
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    path = WORK/paired/'paired.npz' if paired else WORK/'study.npz'
    with np.load(path,allow_pickle=False) as source:
        data = dict(source)
    if paired:
        if set(data['block'])!={0,1,2}:
            raise ValueError('all three blocks required')
        data['clip'] = data['block']*10000+data['frame']
        data['time'] = data['frame']
        data['x'] = np.stack((data['gray'],np.zeros_like(data['gray'])),1)
    raw = torch.from_numpy(data['x'])
    y = torch.from_numpy(data['y']).long()
    hog = cv2.HOGDescriptor((96,56),(16,16),(8,8),(8,8),9)

    def gradients(x):
        return torch.from_numpy(np.stack([hog.compute(a[0]).ravel() for a in x.numpy()]))

    zhog = gradients(raw)
    zgray,zmove = [channels(raw,m) for m in (False,True)]
    # Fixed mask covers the 64-pixel centred silhouette without encoding its height.
    masked = raw.clone()
    masked[:,:,:,12:84] = 128
    zbg = gradients(masked)
    if include_mobile:
        mobile = backbone()
        trunk = mobile[:-3]
        tail = mobile[-3:]
        features = batch(lambda a:trunk(mobile_inputs(a)),raw)
        zpre = batch(lambda a:pool(tail(a)),features)
        print('Frozen prefix cached',features.shape,flush=True)
    rows = []
    for fold,tr,te in splits(data):
        def save(method,seed,logits,forward,start):
            seconds = round(perf_counter()-start,3)
            med,p95 = measure(forward,raw[te])
            meta = dict(test=fold,method=method,seed=seed,fit_predict_s=seconds,ms50=med,ms95=p95)
            result = evaluate(data,te,logits,meta)
            rows.extend(result)
            print(fold,method,seed,[round(r['balanced'],3) for r in result],med,flush=True)
            table(path.parent/'study.csv',rows)

        for name,z in [('context_HOG',zbg),('HOG',zhog)]:
            start = perf_counter()
            w = ridge(z,y,tr)
            save(name,0,F.normalize(z[te])@w,lambda a:F.normalize(gradients(a))@w,start)
        if include_mobile:
            start = perf_counter()
            w = ridge(zpre,y,tr)
            save('ImageNet_frozen',0,zpre[te]@w,lambda a:pool(mobile(mobile_inputs(a)))@w,start)
        for seed in seeds:
            methods = ('scratch_gray','scratch_augmented') if paired else (
                'scratch_gray','scratch_motion','scratch_augmented')
            for method in methods:
                torch.manual_seed(seed)
                start = perf_counter()
                model = compact().to(memory_format=torch.channels_last)
                use_motion = not paired and method!='scratch_gray'
                z = zmove if use_motion else zgray
                tune(model,z,y,torch.as_tensor(tr),10,augment=method=='scratch_augmented')
                save(method,seed,batch(model,z[te]),lambda a:model(channels(a,use_motion)),start)
            if include_mobile:
                torch.manual_seed(seed)
                start = perf_counter()
                adapted = copy.deepcopy(tail)
                # Train a temporary supervision head and the last three blocks.
                model = nn.Sequential(adapted,nn.AdaptiveAvgPool2d(1),nn.Flatten(),nn.Linear(576,5))
                tune(model,features,y,torch.as_tensor(tr),5,transfer=True)
                z = batch(lambda a:pool(adapted(a)),features)
                w = ridge(z,y,tr)
                save('ImageNet_tuned',seed,z[te]@w,
                     lambda a:pool(adapted(trunk(mobile_inputs(a))))@w,start)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds',type=int,nargs='+',default=[703,704,705])
    parser.add_argument('--local-only',action='store_true',help='Skip the pretrained checkpoint')
    parser.add_argument('--paired',help='Matched exposure directory under Results/Recognition')
    opts = parser.parse_args()
    experiment(opts.seeds,not opts.local_only,opts.paired)
