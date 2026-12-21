"""Read the vicinity of the training ramp in a crosswind-runway-aligned frame."""
from sitegeo import ROOT,llh,np,read_json
from field_surface import forward,right
from registration import extent,xy
from scenery_scan import out,cv2,cloud
east=-right;north=-forward
basis=np.stack((east,north))
anchor=np.array([620.,810.])
def en(pt):return np.asarray(pt)@basis+anchor
def local(pt):return (np.asarray(pt)-anchor)@basis.T
def map_source(w=520,h=630,m=1):
    y,x=np.indices((int(h/m),int(w/m)))
    pt=en(np.stack([x*m-w/2,h/2-y*m],2))
    uv=xy(llh(np.dstack([pt,np.zeros_like(x)]) .reshape(-1,3)),extent)
    rgb=cv2.imdecode(np.fromfile(ROOT/'Data/USGS/KDAB_USGS_Ortho_4096.png',np.uint8),cv2.IMREAD_COLOR)
    return cv2.remap(rgb,uv.reshape(*x.shape,2).astype('f'),None,cv2.INTER_CUBIC)
def survey():
    w=520;h=630;m=.5
    img=map_source(w,h,m)
    def at(point):return np.rint((np.asarray(point)*[1,-1]+[w/2,h/2])/m).astype('i')
    for x in np.arange(-240,260,40):
        for y in np.arange(-280,302,40):
            i,j=at([x,y])
            cv2.drawMarker(img,(i,j),(166,228,232),cv2.MARKER_CROSS,5,1)
            if x==-240 or x==240 or x==0:cv2.putText(img,str(y),(i,j-5),0,.37,(145,250,232),1,cv2.LINE_AA)
        for y in [-280,0,280]:
            i,j=at([x,y])
            cv2.putText(img,str(x),(i-11,j+15),0,.37,(160,255,180),1,cv2.LINE_AA)
    cv2.imencode('.png',img)[1].tofile(out/'RampScan.png')
    p=cloud()
    q=p[(abs(p[:,0]-anchor[0])<440)&(abs(p[:,1]-anchor[1])<440)]
    idx=at(local(q[:,:2]))
    keep=(idx>=0).all(1)&(idx<[img.shape[1],img.shape[0]]).all(1)
    for (x,y),(_,_,z,k) in zip(idx[keep],q[keep]):
        if z>1:cv2.circle(img,(x,y),2,(15,60,255) if k==6 else (160,250,215),-1)
    cv2.imencode('.png',img)[1].tofile(out/'RampReturns.png')
if __name__=='__main__':survey()
