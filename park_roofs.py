"""Infer roof sections from cached high-density LAS class 6 points near MicaPlex."""
from sitegeo import *
from detail import cam
import cv2

def cloud():
    pts=np.load(ROOT/'Data/Lidar/points_300_11.npy',mmap_mode='r')
    a=pts[pts[:,3]==6]
    return enu(a[:,0],a[:,1],a[:,2]+geoid)

def parcels():
    p=cloud()
    ij=np.rint((p[:,:2]-cam[:2])*2+600).astype('i')
    mask=np.zeros((1200,1200),'uint8')
    mask[ij[:,1],ij[:,0]]=255
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((5,5),'uint8'))
    contours=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    for idx,c in enumerate(sorted(contours,key=cv2.contourArea,reverse=True)):
        area=cv2.contourArea(c)*.25
        if area<11.25:continue
        inside=np.zeros_like(mask)
        cv2.drawContours(inside,[c],0,1,-1)
        points=p[inside[ij[:,1],ij[:,0]]>0]
        box=cv2.minAreaRect(points[:,:2].astype('f'))
        center,wh,theta=box
        if wh[0]<wh[1]:theta+=90
        theta=np.radians(theta%180)
        mat=np.array([[np.cos(theta),np.sin(theta)],[np.sin(theta),-np.cos(theta)]])
        uv=(points[:,:2]-center)@mat.T
        lo,hi=np.percentile(uv,[.27,99.73],axis=0)
        center=center+((lo+hi)/2)@mat
        local=(points[:,:2]-center)@mat.T
        yield idx,c,center,hi-lo,mat,local,points[:,2],area

def survey():
    im=np.full((1664,1664,3),25,np.uint8)
    for idx,c,center,dimensions,mat,uv,z,area in parcels():
        t=np.degrees(np.arctan2(*mat[0,::-1]))
        profile=np.array([np.median(v) for v in np.array_split(z[uv[:,1].argsort()],10)])
        pct=np.percentile(z,[2,25,50,75,98])
        print(idx,(center-cam[:2]).round(1),dimensions.round(2),round(area/np.prod(dimensions),2),round(t,2),pct.round(2),profile.round(2))
        xy=(center-cam[:2]+uv@mat)*[3,-3]+832
        i,j=np.rint(xy).astype(int).T
        ok=(i>=0)&(i<1664)&(j>=0)&(j<1664)
        colors=cv2.applyColorMap(((z-pct[2])*90+127).clip(0,255).astype('uint8'),cv2.COLORMAP_TURBO)
        im[j[ok],i[ok]]=colors[ok,0]
        point=tuple(np.rint((center-cam[:2])*[3,-3]+832).astype(int))
        for color,width in [((0,0,0),6),((255,255,255),2)]:
            cv2.putText(im,str(idx),point,0,.84,color,width,cv2.LINE_AA)
    cv2.imencode('.png',cv2.resize(im,(1248,1248),interpolation=cv2.INTER_AREA))[1].tofile(ROOT/'Results/RoofSections.png')
if __name__=='__main__':survey()
