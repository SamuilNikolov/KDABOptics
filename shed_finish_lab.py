"""Opt-in finish for the eight local airport envelopes crossing the DA42 sightline.
All positions, heights and faces stay fixed. Sheet age, doors and glints are illustrative."""
import cv2,numpy as np,sys
from hybrid_site import base,tiles,read_json,save_json
from surface_probe import parts
from roof_finish_lab import material
from audit_tiles import inspect
cv2.setNumThreads(1)
folder=base/'ShedLab'
original=base/'Hybrid/neighborhoods.glb'
rng=np.random.default_rng(210720)
def noise(h,w,a,b):
    return cv2.resize(rng.standard_normal((a,b),dtype='f'),(w,h),interpolation=cv2.INTER_CUBIC)
def roofs(w,h,dimensions,tone):
    width,depth=dimensions
    x=np.linspace(0,width,w,dtype='f')[None,:]
    y=np.linspace(0,depth,h,dtype='f')[:,None]
    # A rolled seam between painted sheets. Dark drip margins and
    # weathering vary across each roof without baking in a sun direction.
    pitch=width/round(width/.61)
    rib=abs((x+pitch*.5)%pitch-pitch*.5)
    q=(x/pitch).astype(int)
    gain=rng.normal(0,5,int(q.max())+1).astype('f')[q]
    edge=np.minimum(np.minimum(x,width-x),np.minimum(y,depth-y))
    oxid=np.clip(.42+noise(h,w,7,10)*.29,0,1)
    rough=noise(h,w,6,round(width*2))
    run=rough*(3+5*abs(y/depth-.5))+noise(h,w,15,75)*3
    stain=oxid*21+np.exp(-edge/.34)*33
    seams=-42*np.exp(-rib/.04)+14*np.exp(-abs(rib-.06)/.033)
    fasteners=((abs((y+.75)%1.5-.75)<.049)&(abs(rib-.115)<.026))
    # Ridge caps and their joints have a smaller runoff value.
    cap=abs(y-depth*.5)
    value=gain+run-stain+seams-25*fasteners+noise(h,w,h,w)*2
    value=np.where(cap<.15,10+5*rough-24*(abs((x+1.5)%3-1.5)<.05),value)
    value-=17*(abs(cap-.17)<.055)
    color=np.clip(value[:,:,None]+tone,28,235).astype('uint8')
    smooth=np.clip(134+oxid*44+.75*stain+rough*5-10*(rib<.06),105,232).astype('uint8')
    return color,smooth
def siding(w,h,k):
    x=np.arange(w,dtype='f')[None,:]/18
    y=np.linspace(0,1,h,dtype='f')[:,None]
    basecolor=np.array([[193,191,183],[174,171,159],[195,194,188],[173,164,149]][k])
    pitch=[14.,12.,16.,11.5][k]
    u=x%pitch
    age=noise(h,w,6,204)*5+noise(h,w,h,w)*2
    runoff=23*np.exp(-y/.065)+37*np.exp(-(1-y)/.09)
    v=age-runoff-26*(x%.34<.065)+8*(x%.34>.27)
    col=v[:,:,None]+basecolor
    door=(u>1.15)&(u<pitch-.4)&(y>.215)&(y<.94)
    seam=(y%.066<.008)*21+(u%2.55<.08)*20
    bay=np.floor(x/pitch).astype(int)
    tint=rng.uniform(-12,12,int(bay.max())+1).astype('f')[bay]
    patched=rng.random((18,int(bay.max())+1))<.07
    repair=patched[(y*15.15).astype(int),bay]
    track=np.minimum(abs(u-1.15),abs(u-(pitch-.4)))
    grime=np.exp(-track/.23)*(25+15*y)+24*np.exp(-abs(y-.94)/.051)
    coat=tint+age*.64-runoff-seam-17*np.exp(-(y-.21).clip(0)/.06)+12*repair-grime
    col=np.where(door[:,:,None],coat[:,:,None]+[159,157,154],col)
    pane=door&(y>.34)&(y<.427)&(u%1.25>.09)
    pane_tint=9*noise(h,w,3,22)+rng.uniform(-8,7,int(w/18)+2).astype('f')[x.astype(int)]
    horizon=.382+.006*np.sin(x*.8)+.003*noise(h,w,1,140)
    reflection=pane_tint+21*(y<horizon)+12*np.exp(-abs(y-.35)/.016)
    col[pane]=[75,61,51]+reflection[pane,None]
    col[(y>.07).repeat(w,1)&(y<.119)]=[106,86,70]
    col[(u>.19)&(u<.88)&(y>.59)&(y<.946)]=[89,82,74]
    col[(u>.28)&(u<.74)&(y>.615)&(y<.732)]=[63,51,43]
    col[(u>.62)&(u<.82)&(y>.76)&(y<.775)]=[182,177,171]
    col[door&(u>pitch*.48)&(u<pitch*.53)&(y>.812)&(y<.844)]=[76,68,62]
    col[(track<.06)&(y>.20)&(y<.95)]=[69,67,66]
    col[(u>.91)&(u<1.08)&(y>.77)&(y<.94)]=[55,150,192]
    col[(u>.91)&(u<1.08)&(y>.77)&(y<.94)&(y%.055<.012)]=[47,52,56]
    col[(u<.11)&(y>.12)]=[113,108,103]
    col[(u>1.2)&(u<1.86)&(y>.158)&(y<.19)]=[226,219,203]
    rough=np.where(pane,79,190+age).clip(68,220).astype('uint8')
    return col.clip(16,244).astype('uint8'),rough
def build(quick):
    _,p,f,uv=next(parts(original))
    pts=p[f];xyz=pts.mean(1)
    flat=np.ptp(pts[:,:,2],axis=1)<.001
    near=(xyz[:,0]>830)&(xyz[:,0]<1180)&(xyz[:,1]>-15)&(xyz[:,1]<270)
    levels=np.unique(pts[near&flat,0,2])
    assert len(levels)==8
    coords=uv*[2048,2560]
    if not quick:
        atlas=np.full((4096,4096,3),128,'uint8')
        atlas[:2560,:2048]=inspect(original)[3]
        mask=np.full((4096,4096),224,'uint8')
    def put(x,y,size,block):
        w,h=size
        for plane,target in zip(block,[atlas,mask]):
            target[y:y+h,x:x+w]=cv2.copyMakeBorder(plane,8,8,8,8,cv2.BORDER_REPLICATE)
    changed=np.zeros(len(p),bool)
    for k,z in enumerate(levels):
        ids=np.unique(f[near&flat&(pts[:,0,2]==z)])
        xy=p[ids,:2]
        center,wh,angle=cv2.minAreaRect(xy.astype('f'))
        t=np.radians(angle+(90 if wh[1]>wh[0] else 0))
        basis=np.array([[np.cos(t),np.sin(t)],[-np.sin(t),np.cos(t)]])
        local=(xy-center)@basis.T
        size=np.ptp(local,axis=0)
        coords[ids]=[2056,8+k*384]+(local-local.min(0))/size*[2032,368]
        changed[ids]=True
        if not quick:
            tone=np.array([183,185,182])+rng.uniform(-14,14)
            put(2048,k*384,(2048,384),roofs(2032,368,size,tone))
    hangar=(uv[f,1]*2560>=2308)&(uv[f,1]*2560<=2428)
    walls=near&~flat&np.isin(pts[:,:,2].max(1),levels)&hangar.all(1)
    ids=np.unique(f[walls])
    assert not changed[ids].any()
    old=uv[ids]*[2048,2560]
    assert np.all((old[:,1]>=2308)&(old[:,1]<=2428))
    block=np.full(len(ids),-1,dtype=int)
    for i,z in enumerate(levels):
        subset=np.unique(f[walls&(pts[:,:,2].max(1)==z)])
        block[np.isin(ids,subset)]=i%4
    assert len(ids)>0 and np.all(block>=0)
    coords[ids,0]=8+1.8*(old[:,0]-5)
    coords[ids,1]=2568+block*256+(old[:,1]-2309)*240/118
    assert coords[ids,0].max()<2042
    changed[ids]=True
    assert not np.any(changed[f].any(1)!=changed[f].all(1))
    assert np.allclose(coords[~changed],uv[~changed]*[2048,2560])
    print('roof count',len(levels),'modified triangles',int(changed[f[:,0]].sum()),'out of',len(f))
    if quick:
        for k in range(4):siding(240,128,k)
        roofs(256,128,(32,18),np.array([179,181,184]))
        return
    for k in range(4):put(0,2560+256*k,(2048,256),siding(2032,240,k))
    folder.mkdir(exist_ok=True)
    previous=tiles.out
    try:
        tiles.out=folder
        node=tiles.glb('hangars.glb',p,f,coords/4096,atlas)
        material(folder/'hangars.glb',mask)
    finally:tiles.out=previous
    q,g,v,img,_=inspect(folder/'hangars.glb')
    assert np.array_equal(p,q) and np.array_equal(g,f) and np.array_equal(atlas,img)
    assert np.allclose(v,coords/4096)
    sample=cv2.vconcat([img[:768,2048:3500],img[2560:3072,:1452]])
    preview=cv2.resize(sample,(726,640),interpolation=cv2.INTER_AREA)
    cv2.imencode('.png',preview)[1].tofile('Results/Overnight/ShedMaterialQA.png')
    save_json('Results/Overnight/ShedFinish.json',dict(roof_sections=len(levels),
        changed_faces=int(changed[f[:,0]].sum()),source_faces=len(f),source_vertices=len(p),
        geometry_unchanged=True,roughness_min=int(mask.min()),roughness_max=int(mask.max()),
        finish='illustrative materials on local airborne lidar envelopes'))
    node['content']['uri']='ShedLab/hangars.glb'
    for prefix in ('','Cable'):
        for name in ('CopseLab','MeadowLab','RoofLab','RoofMeadowLab'):
            manifest=read_json(base/(prefix+name+'.json'))
            layers=manifest['root']['children']
            idx,=[i for i,item in enumerate(layers) if item['content']['uri']=='Hybrid/neighborhoods.glb']
            layers[idx]=node
            save_json(base/('Shed'+prefix+name+'.json'),manifest)
    print('Checked all vertices, faces, UVs and albedo. Wrote eight isolated manifests.')
if __name__=='__main__':build('--check' in sys.argv)
