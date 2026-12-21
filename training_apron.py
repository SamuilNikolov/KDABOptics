"""Retexture only a subset of existing triangles. The ground surface is unchanged."""
from ramp_scan import en,local,cv2,np
from scenery_scan import inspect,original,out,save_json,read_json
from stands import taxi_line
W,H=1792,4096
origin=np.array([-73.,-33.])
def pixel(local_xy):
    return (local_xy-origin)*[10.,-10.]+[W/2-.5,H/2-.5]

def paint(tex):
    rng=np.random.default_rng(303789)
    h,w=tex.shape[:2]
    def at(pts):return np.rint(pixel(np.asarray(pts))*16).astype('i')
    def path(pts,value,width=.14):
        cv2.polylines(paved,[at(pts)],False,value,max(1,round(width*10)),cv2.LINE_AA,4)
    def line(pts,value,width=.14):
        path(pts,(51,51,51),width+.14)
        path(pts,value,width)
    def poly(pts,canvas,val):cv2.fillPoly(canvas,[at(pts)],val,cv2.LINE_AA,4)
    mask=np.zeros((H,W),np.uint8)
    poly([[-114.2,-207],[-114.2,143.6],[-37.4,143.6],[-37.4,-212],[-39.,-218.2],[-107.,-218.2]],mask,255)
    poly([[-43,-212.5],[-38,42],[-34.,40],[-27.,-36],[-6.,-146],[-26.,-218.3]],mask,255)
    # Pavement strips, seams and restrained repair patches.
    paved=np.full((h,w,3),[95,94,96],dtype=np.uint8)
    for x in range(-115,0,4):
        k=int(rng.integers(87,103))
        poly([[x,-221],[x,151],[x+4,151],[x+4,-221]],paved,(k+1,k,k))
        path([(x,-221),(x,151)],(75,75,76),.06)
    for _ in range(260):
        xy=rng.uniform([-112,-220],[-21,143])
        scale=rng.uniform([.3,.28],[3.7,4.9])
        rect=xy+scale*np.array([[0,0],[.03,1],[1,1],[.97,.06]])
        k=int(rng.integers(70,106))
        poly(rect,paved,(k+2,k,k))
    yellow=(42,169,221);white=(184,185,190)
    for x in [-89.9,-65.7]:
        line([(x,-217),(x,146)],yellow,.18)
    for x in [-113.6,-38.4]:
        for d in (0.,.34):path([(x+d,-211),(x+d,140)],white,.15)
    for y in (-208.,-20.,120.):
        line([(-114.,y),(-65.7,y)],yellow,.16)
    manifest=read_json(out/'parking.json')
    for i,slot,x,y,sign in manifest['marks']:
        dest=taxi_line(i)
        line([(dest,y),(x-2.42*sign,y)],yellow)
        path([(x+2.76*sign,y),(x-2.9*sign,y)],white,.12)
        path([(x+2.74*sign,y-3.92),(x+2.74*sign,y+3.92)],white,.14)
        for s in [-1,1]:
            path([(x-2.8*sign,y+3.82*s),(x-2.8*sign,y+5.1*s),(x+.19*sign,y+5.1*s)],white,.13)
            for dx,dy in [(.55,3.86),(-2.82,1.16)]:
                xx,yy=x+sign*dx,y+s*dy
                path([(xx-.19,yy),(xx+.19,yy)],yellow,.26)
        if -208<y<139:
            id=f'{i+1}{slot+16:02d}'
            xy=tuple(np.rint(pixel(np.array([x-1.5,y+4.3]))).astype('i'))
            cv2.putText(paved,id,xy,cv2.FONT_HERSHEY_SIMPLEX,.43,(92,149,181),1,cv2.LINE_AA)
    # Preserve the edge transition onto the underlying orthophoto.
    mask=cv2.GaussianBlur(mask,(29,29),4)
    small=rng.standard_normal((H,W),dtype='f')
    wide=cv2.resize(rng.standard_normal((H//25,W//25),dtype='f'),(W,H),interpolation=cv2.INTER_CUBIC)
    noise=small*5.2+wide*2.4
    for i in range(3):
        pix=paved[:,:,i].astype('f')+noise
        tex[:,:,i]=np.clip(tex[:,:,i]+mask*((pix-tex[:,:,i])/255.),0,255)
    result=cv2.resize(tex,(532,1216),interpolation=cv2.INTER_AREA)
    cv2.imencode('.png',result)[1].tofile(out/'TrainingRamp.png')
    return tex

def bake(glb):
    p,f,uv,tex,groups=inspect(original/'surface_field_EN.glb')
    assert groups==1 and tex.shape[:2]==(3072,4096)
    uv0=(p[:,:2]-[992,736])*[2/4096.,-2/3072.]+.5
    assert np.max(abs(uv0-uv))<1e-6
    plan=local(p[:,:2])
    cent=plan[f].mean(1)
    mask=(abs(cent-origin)<[72,195]).all(1)
    mask&=(abs(plan[f]-origin)<[89.58,204.78]).all((1,2))
    area=plan[f[~mask]].mean(1)
    assert not ((abs(area[:,0]+74)<42)&(abs(area[:,1]+35)<180)).any()
    def split(select,name,coords,image):
        used,tri=np.unique(f[select].ravel(),return_inverse=True)
        assert np.array_equal(used[tri],f[select].ravel())
        assert coords[used].min()>0 and coords[used].max()<1
        return glb(name,p[used],tri.reshape(-1,3),coords[used],image)
    tiles={'eastern':split(~mask,'eastern.glb',uv,tex)}
    # Sample the preexisting coastal ortho at pixel centers in the rotated frame.
    patch=np.empty((H,W,3),np.uint8)
    for j in range(0,H,256):
        y,x=np.indices((256,W))
        coords=en((np.stack([x,y+j],2)-[W/2-.5,H/2-.5])*[.1,-.1]+origin)
        coords=(coords-[992,736])*[2,-2]+[2047.5,1535.5]
        patch[j:j+256]=cv2.remap(tex,coords.astype('f'),None,cv2.INTER_CUBIC)
    coord=(pixel(plan)+.5)/[W,H]
    tiles['surface_training']=split(mask,'surface_training.glb',coord,paint(patch))
    print('Training apron triangles',mask.sum(),'of',len(f))
    for k,node in tiles.items():save_json(out/(k+'.json'),node)
    return tiles
