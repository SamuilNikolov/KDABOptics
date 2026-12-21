"""Prepare MicaPlex intensity and low-obstruction layers from cached USGS EPT only."""
from sitegeo import *
from detail import cam
from concurrent.futures import ThreadPoolExecutor
import laspy,cv2
base=ROOT/'Data/Lidar'
mapper=pyproj.Transformer.from_crs(4326,3857,always_xy=True)
inv=pyproj.Transformer.from_crs(3857,4326,always_xy=True)
x0,y0=mapper.transform(*roof_xy)
N=2048
GSD=.25

def read(file):
    with laspy.open(file) as src:
        l,b,z=src.header.mins
        r,t,z=src.header.maxs
        if l>x0+300 or r<x0-300 or t<y0-300 or b>y0+300:return
        a=src.read()
    x,y,h=a.xyz.T
    ok=(abs(x-x0)<300)&(abs(y-y0)<300)
    if not np.any(ok):return
    lon,lat=inv.transform(x[ok],y[ok])
    pts=enu(lon,lat,h[ok]+geoid)-cam*[1,1,0]
    ij=np.floor(pts[:,:2]*[4,-4]+N/2).astype(np.int32)
    valid=((ij>=0)&(ij<N)).all(axis=1)
    return ij[valid],pts[valid,2],np.asarray(a.classification)[ok][valid],a.intensity[ok][valid]

def prepare():
    cells=np.zeros((N,N),np.float32)
    total=np.zeros_like(cells)
    roof=np.zeros_like(cells)
    other=np.full_like(cells,-100)
    ground=np.full_like(cells,-100)
    files=sorted(base.glob('*.laz'))
    accepted=[]
    with ThreadPoolExecutor(4) as pool:
        for path,data in zip(files,pool.map(read,files)):
            if data is None:continue
            accepted.append(path.name)
            (x,y),z,k,i=data[0].T,*data[1:]
            ok=k==2
            idx=y[ok],x[ok]
            np.add.at(total,idx,i[ok])
            np.add.at(cells,idx,1)
            np.maximum.at(ground,idx,z[ok])
            ok=k==1
            np.maximum.at(other,(y[ok],x[ok]),z[ok])
            ok=k==6
            roof[y[ok],x[ok]]=1
    density=cv2.GaussianBlur(cells,(7,7),.86)
    intensity=cv2.GaussianBlur(total,(7,7),.86)/density.clip(.01)
    z=cv2.dilate(ground,np.ones((13,13),np.uint8))
    h=np.where(z<-80,0,np.maximum(other-z,0))
    stats=dict(nodes=accepted,ground_points=int(cells.sum()),cell_m=GSD,edge=N,
        quantiles=np.percentile(intensity[density>.25],[1,5,10,30,50,75,95,99]).tolist())
    print(len(accepted),stats['ground_points'],stats['quantiles'])
    save_json('Results/scan.json',stats)
    np.savez_compressed(ROOT/'Results/parking.npz',intensity=np.rint(intensity).astype(np.uint16),
        density=(density*100).clip(0,255).astype(np.uint8),roof=roof.astype(np.uint8),height=(h*100).clip(0,65000).astype(np.uint16))

def layers():
    with np.load(ROOT/'Results/parking.npz') as d:
        return d['intensity'].astype('f'),d['density'].astype('f')/100,d['height']*.01,d['roof']
def view():
    intensity,d,h,roof=layers()
    gray=np.clip((intensity-4500)/140,0,255).astype(np.uint8)
    rgb=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
    rgb[cv2.dilate(roof,np.ones((3,3)))>0]=[170,122,68]
    rgb[(h>.60)&(h<2.2)]=[60,141,255]
    rgb[h>=2.2]=[74,142,43]
    for t in range(-240,241,20):
        col=(254,180,45)
        x=1024+t*4
        cv2.line(rgb,(x,0),(x,2047),col)
        cv2.line(rgb,(0,x),(2047,x),col)
        for off in (16,670,1310,1950):
            cv2.putText(rgb,str(t),(x+2,off),0,.54,col,1,cv2.LINE_AA)
            cv2.putText(rgb,str(-t),(off,x-2),0,.54,col,1,cv2.LINE_AA)
    for name,im in [('CampusSurvey',rgb[384:1744,384:1744]),('Intensity',cv2.resize(gray,(1024,1024),interpolation=cv2.INTER_AREA))]:
        cv2.imencode('.png',im)[1].tofile(ROOT/f'Results/{name}.png')
if __name__=='__main__':
    if '--view' not in sys.argv:prepare()
    view()
