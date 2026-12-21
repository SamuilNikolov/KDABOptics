"""Top-down data diagnostics for the measured roof and tree line. North is up."""
from tiles import *
def grid():
    cloud=np.load(ROOT/'Data/Lidar/points_300_11.npy',mmap_mode='r')
    cam=enu(*roof_xy,22.38+geoid)
    g=np.full((3,2160,2160),-100,np.float32)
    for j,cl in enumerate((1,2,6)):
        b=cloud[cloud[:,3]==cl]
        xy=enu(b[:,0],b[:,1],b[:,2]+geoid)
        ij=np.rint((xy[:,:2]-cam[:2])*[4,-4]+1080).astype(int)
        np.maximum.at(g[j],(ij[:,1],ij[:,0]),xy[:,2])
    return g
def top():
    g=grid()
    a=np.maximum.reduce(g)
    d=cv2.dilate(a,np.ones((3,3),np.uint8))
    im=cv2.applyColorMap(np.clip((d+5)*11,0,255).astype(np.uint8),cv2.COLORMAP_TURBO)
    cv2.drawMarker(im,(1080,1080),(255,255,255),cv2.MARKER_CROSS,24,3)
    cv2.imencode('.png',cv2.resize(im,(1000,1000)))[1].tofile(ROOT/'Results/LidarPark.png')
    roof=cv2.applyColorMap(np.clip((d-9)*45,0,255).astype(np.uint8),cv2.COLORMAP_TURBO)
    cv2.drawMarker(roof,(1080,1080),(255,255,255),cv2.MARKER_CROSS,12,1)
    cv2.imencode('.png',cv2.resize(roof[880:1280,980:1380],(800,800),interpolation=cv2.INTER_NEAREST))[1].tofile(ROOT/'Results/LidarRoof.png')
    x,y=np.rint([(roof_xy[0]-west)/(east-west)*4096,(north-roof_xy[1])/(north-south)*4096]).astype(int)
    cv2.imencode('.png',cv2.resize(rgb[y-196:y+196,x-185:x+185],(840,840)))[1].tofile(ROOT/'Results/OrthoPark.png')
    for i in range(-3,6):
        r=g[2,1060:1100,1080+i*4:1084+i*4]
        print(i,np.round(np.percentile(r[r>-100],[5,25,50,75,95]),2))
if __name__=='__main__':top()
