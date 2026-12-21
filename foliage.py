"""Masked crossed-crown proxies for distant 3DEP canopy returns.
Tree type and distribution within a sample are inferred. Never used for ranging.
"""
from sitegeo import *
from PIL import Image
from functools import lru_cache
import cv2
W=512
@lru_cache(maxsize=1)
def atlas():
    rng=np.random.default_rng(1723)
    atlas=np.zeros((W*4,W*4,4),np.uint8)
    for k in range(16):
        patch=atlas[k//4*W:(k//4+1)*W,k%4*W:(k%4+1)*W]
        stem=np.zeros((W,W),np.uint8)
        def branch(p,q,t):
            cv2.line(stem,tuple(np.rint(p).astype(int)),tuple(np.rint(q).astype(int)),255,t,cv2.LINE_AA)
        # Build projected cluster density around individual branches.
        h=rng.uniform(.27,.49)*W
        a=rng.uniform(116,193)
        b=min(h-17,rng.uniform(101,209))
        if k%4==0:h,a,b=151.,187.,93.
        if k%4==1:h,a,b=220.,124.,186.
        center=np.array([rng.uniform(237,276),h+17])
        root=np.array([256,W-6])
        joint=np.array([256,int(W*rng.uniform(.695,.831))])
        branch(root,joint,12)
        branch(joint,center,8)
        buds=np.zeros_like(stem,dtype='f')
        for i in range(36):
            phi=i*2.4
            tip=center+np.array([a*c(phi),b*s(phi)])*(i/36)**.5
            tip[1]=max(45,tip[1])
            node=joint+rng.uniform(.02,.4)*(center-joint)
            bend=node+[.42*(tip[0]-node[0]),-.65*(node[1]-tip[1])]
            branch(node,bend,int(rng.integers(3,8)))
            branch(bend,tip,3)
            for j in range(8):
                q=tip+rng.normal(size=2)*19
                q=np.clip(q,[36,28],[W-36,W-148])
                branch(tip,q,1)
                cv2.circle(buds,tuple(q.astype(int)),int(rng.integers(9,27)),float(rng.uniform(.35,1.)), -1)
        def noise(n):return cv2.resize(rng.standard_normal((n,n),dtype='f'),(W,W),interpolation=cv2.INTER_CUBIC)
        light=noise(18)
        medium=noise(49)
        fine=noise(149)
        micro=noise(395)
        shape=cv2.GaussianBlur(buds,(0,0),9)
        crown=shape+.085*medium+.10*fine+.068*micro
        mask=(crown>.263)&(shape>.045)
        alpha=np.where(mask,255,stem)
        alpha[:8,:]=0
        alpha[:,:7]=0
        alpha[:,-7:]=0
        # Colour in transparent areas reduces fringes when generating mips.
        hue=np.array([[54,96,77],[48,83,75],[46,102,94],[60,106,87],[39,77,55],[50,88,65]])[k%6]
        y=np.arange(W)[:,None]
        gr=light*11+medium*8+fine*8+micro*6+25*(shape-.42)+32*(h-y)/W
        leaves=np.clip(hue+gr[:,:,None],19,162)
        wood=np.clip([49,63,73]+(micro*5+medium*4)[:,:,None],28,111)
        patch[:,:,:3]=np.where(((stem>0)&(~mask))[:,:,None],wood,leaves)
        patch[:,:,3]=alpha
    return atlas

def mesh(sites,base,top,width,n=2,seed=449,keep=None):
    rng=np.random.default_rng(seed)
    count=len(sites)
    angle=rng.uniform(0,np.pi,count)
    idx=rng.integers(0,16,count)
    root=np.column_stack([sites,base-.47])
    peak=np.column_stack([sites,top+.38])
    faces=np.array([[0,1,2],[0,2,3]])[None]+4*np.arange(count*n)[:,None,None]
    positions=[];uv=[]
    for i in range(n):
        phi=angle+np.pi*i/n
        vec=np.column_stack([c(phi),s(phi),np.zeros(count)])*width[:,None]*.5
        points=np.stack([root-vec,root+vec,peak+vec,peak-vec],axis=1)
        positions.append(points.reshape(-1,3))
        tile=idx if i==0 else (idx+4*rng.integers(1,4,count))%16
        anchor=np.stack([tile%4,tile//4],axis=1)
        tex=anchor[:,None,:]+[[.008,.99],[.992,.99],[.992,.016],[.008,.016]]
        uv.append(tex.reshape(-1,2)*.25)
    points,uv=np.vstack(positions),np.vstack(uv)
    if keep is not None:
        # Sample the entire district before exclusions so every unaffected tree
        # keeps its exact orientation, silhouette and UVs.
        select=np.repeat(np.tile(keep,n),4)
        points=points[select]
        uv=uv[select]
        faces=faces[:keep.sum()*n]
    return points,faces.reshape(-1,3),uv,atlas()

def groves(q,z,height,tree):
    # Prefer taller local returns and leave selected neighbours in dense canopies.
    rng=np.random.default_rng(112)
    y,x=np.nonzero(tree)
    score=height[y,x]-z[y,x]+rng.uniform(0,4,len(x))
    used=np.zeros_like(tree)
    for k in range(2):
        field=np.full_like(height,-100.)
        field[y,x]=score
        field[cv2.dilate(used.astype('uint8'),np.ones((3,3),np.uint8))>0]=-100
        used|=(field>0)&(field>=cv2.dilate(field,np.ones((3,3),np.uint8)))
    density=cv2.blur(tree.astype('f'),(3,3))
    used|=tree&(rng.random(tree.shape)<(.11+.13*density))
    width=np.clip((height[used]-z[used])*.74+3.8,6.7,11.8)
    from airside import zone_index,zones
    ids=zone_index(q[used])
    keep=ids==0
    excluded={label:int(np.sum(ids==i)) for i,label in enumerate(zones,1)}
    print('District canopy proxies',keep.sum(),'from',len(y),'height samples',flush=True)
    save_json('Results/groves.json',dict(candidates=len(y),crowns=int(keep.sum()),max_radius_m=float(width.max()/2),
        airfield_exclusions=excluded,
        placement='Selected neighbourhood maxima plus sampled infill. Two crossed, fixed depth-masked planes per tree.'))
    return mesh(q[used],z[used],height[used],width,keep=keep)
if __name__=='__main__':
    im=Image.fromarray(atlas()[:,:,[2,1,0,3]])
    under=Image.new('RGB',im.size,(170,200,220))
    under.paste(im,mask=im.getchannel('A'))
    under.resize((896,896),Image.Resampling.LANCZOS).save(ROOT/'Results/CrownAtlas.png')
