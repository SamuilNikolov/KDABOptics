"""Supervised proposal filter trained only on designated synthetic clips."""
import numpy as np,torch
from collections import Counter
from proposals import Patches,network,weights
from study_images import locations,read_json,save_json,segments,image
from scipy.optimize import linear_sum_assignment
TRAIN={'light':('C172P','DA42'),'jets':('B739',)}
HOLDOUT={'light':('DA62',),'jets':('A320neo',)}
def assign(targets,hits):
    """One-to-one matching against visible, non-overlapping targets only."""
    if not hits or not targets:return {}
    src=np.array([t['centroid'] for t in targets])
    dst=np.array([o['center'] for o in hits])
    cam1=np.array([t['camera'] for t in targets])
    cam2=np.array([o['camera'] for o in hits])
    dist=np.linalg.norm(src[:,None]-dst,axis=2)
    maxdist=np.maximum(2.5,.36*np.array([t['size'] for t in targets]))
    cost=dist/maxdist[:,None]
    cost[(cost>1)|(cam1[:,None]!=cam2)]=1.e6
    return {int(a):int(b) for a,b in zip(*linear_sum_assignment(cost)) if cost[a,b]<=1}

def visible(row):
    return [t for t in row['targets'] if t['changed_px']>=3 and not t['ambiguous']]

def dataset():
    samples=[];labels=[];stats={}
    for study,train in TRAIN.items():
        _,folder,out=locations(study)
        rows=read_json(out/'support.json')
        for subject,span in segments(study):
            if subject not in train:continue
            assert subject not in HOLDOUT[study]
            generator=Patches()
            count=Counter()
            for i in span:
                atlas,crc=image(folder/f'{i:04d}.png')
                hits,patches=generator(atlas)
                row=rows[i]
                assert row['png_crc32']==crc
                ids=set(assign(visible(row),hits).values())
                for j,(patch,obj) in enumerate(zip(patches,hits,strict=True)):
                    # Ignore low-contrast or blended targets where the plate is inconclusive.
                    if j not in ids and any(q['camera']==obj['camera'] and (q['ambiguous'] or 0<q['changed_px']<3)
                            and np.linalg.norm(np.array(obj['center'])-q['center'])<max(3,.65*q['size']) for q in row['targets']):
                        count['ignored']+=1
                        continue
                    samples.append(patch)
                    labels.append(float(j in ids))
                    count['positive' if j in ids else 'negative']+=1
            stats[subject]=count
    return np.array(samples),np.array(labels,'f'),stats

def train():
    x,y,stats=dataset()
    print(stats,flush=True)
    assert min(y.sum(),len(y)-y.sum())>12
    torch.set_num_threads(3);torch.manual_seed(395)
    model=network()
    opt=torch.optim.AdamW(model.parameters(),lr=.002,weight_decay=.008)
    X=torch.from_numpy(x);Y=torch.from_numpy(y)
    loss_fn=torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor([min(1.,(len(y)-y.sum())/y.sum())]))
    losses=[]
    for epoch in range(26):
        values=[]
        for ids in torch.randperm(len(y)).split(48):
            batch=X[ids]
            if torch.rand(())<.5:batch=batch.flip(-1)
            if torch.rand(())<.5:batch=batch.flip(-2)
            batch=batch*(.75+.5*torch.rand(len(batch),1,1,1))+.012*torch.randn_like(batch)
            opt.zero_grad()
            loss=loss_fn(model(batch).flatten(),Y[ids])
            loss.backward()
            opt.step()
            values.append(float(loss.detach()))
        losses.append(float(np.mean(values)))
    np.savez(weights,**{k:v.detach().cpu().numpy() for k,v in model.state_dict().items()})
    summary=dict(train=TRAIN,held_out=HOLDOUT,counts=stats,examples=len(y),loss=losses,parameters=sum(p.numel() for p in model.parameters()),
                 labels='one-to-one assignment against projected envelopes with >=3 changed pixels relative to a clean plate')
    save_json(weights.with_name('learning.json'),summary)
    print(len(y),'examples',summary['parameters'],'parameters',losses[0],losses[-1])
if __name__=='__main__':train()
