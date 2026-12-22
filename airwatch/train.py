"""Train a local multi-task detector and export one fixed-shape inference graph."""
import argparse
import time

import numpy as np
import torch
from torch import nn

from .recordings import MODELS, WORK

BATCH = 8
MODEL = WORK / 'detail.onnx'


def network():
    layers = []
    cin = 2
    for cout,stride in [(12,2),(18,2),(24,2),(36,2)]:
        layers += [nn.Conv2d(cin,cout,3,stride,1,bias=False),nn.BatchNorm2d(cout),nn.ReLU()]
        cin = cout
    return nn.Sequential(*layers, nn.Flatten(), nn.Linear(36*4*6,96), nn.ReLU(), nn.Linear(96,15))


def train(epochs, surface=False):
    torch.set_num_threads(5)
    torch.manual_seed(703)
    files = sorted(WORK.glob('0?_*.npz'))
    if len(files)!=10:
        raise RuntimeError('Run python -m airwatch.collect first')
    if surface:
        files += sorted(WORK.glob('surface_0?_*.npz'))
        if len(files)!=20:
            raise RuntimeError('Run python -m airwatch.collect --surface first')
    batches = []
    for p in files:
        with np.load(p,allow_pickle=False) as data:
            batches.append((data['x'],data['y']))
    x,y = [torch.from_numpy(np.concatenate(parts)) for parts in zip(*batches)]
    del batches
    print(x.shape,np.bincount(y[:,0].numpy().astype(int)),flush=True)
    model = network().to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(model.parameters(),lr=.0025,weight_decay=.01)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt,epochs,eta_min=.00015)
    start = time.perf_counter()
    for epoch in range(epochs):
        stats = []
        model.train()
        for ids in torch.randperm(len(x)).split(128):
            images = x[ids].float()
            target = y[ids]
            flip = torch.rand(len(ids))<.5
            images[flip] = images[flip].flip(-1)
            target[flip] *= torch.tensor([1,-1,1,-1,1,1,1,-1,1,-1])
            images *= .65+.7*torch.rand(len(ids),2,1,1)
            images += torch.randn_like(images)*torch.rand(len(ids),1,1,1)*.16
            images[:,1] *= (torch.rand(len(ids),1,1)>.06)
            if surface:
                # Operational contrast can invert between shaded and bright surfaces.
                images[:,0] *= torch.where(torch.rand(len(ids),1,1)<.23,-1.,1.)
                images[:,0] *= (torch.rand(len(ids),1,1)>.12)
            pred = model(images.contiguous(memory_format=torch.channels_last))
            classes = target[:,0].long()
            valid = classes>0
            logits = pred[:,:6]
            loss_cls = nn.functional.cross_entropy(logits, classes,label_smoothing=.015)
            reg = nn.functional.smooth_l1_loss(pred[valid,6:],target[valid,1:],beta=.16,reduction='none')
            loss = loss_cls+3.*reg.mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            stats.append([float(loss.detach()),float((logits.argmax(1)==classes).float().mean())])
        sched.step()
        print(epoch+1, np.mean(stats,axis=0).round(4),round(time.perf_counter()-start,1),flush=True)
        if epoch in [2,6,11,epochs-1]:
            export(model)


def export(model):
    model.eval()
    sample = torch.randn(BATCH,2,56,96)
    path = MODEL.with_suffix('.pending')
    torch.onnx.export(model,sample,str(path),input_names=['patches'],output_names=['estimates'],
                      opset_version=17,dynamo=False)
    import onnxruntime as ort
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    session = ort.InferenceSession(str(path),opt,providers=['CPUExecutionProvider'])
    out = session.run(None,{'patches':sample.numpy()})[0]
    np.testing.assert_allclose(out,model(sample).detach().numpy(),rtol=1e-4,atol=2e-5)
    path.replace(MODEL)
    print('Export verified',MODEL.stat().st_size,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epochs',type=int,default=22)
    parser.add_argument('--surface',action='store_true')
    args=parser.parse_args()
    train(args.epochs,args.surface)
