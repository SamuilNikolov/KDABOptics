"""Local-only Volusia ground reflectance raster, south-positive pixel rows."""
from sitegeo import ROOT,enu,geoid,np,save_json,pyproj
from concurrent.futures import ThreadPoolExecutor
import cv2,laspy
W,H=4096,3072
raw=ROOT/'Data/Lidar'
inv=pyproj.Transformer.from_crs(3857,4326,always_xy=True)
layers=ROOT/'Results/field_scan.npz'

def read(path):
    with laspy.open(path) as reader:
        pts=reader.read()
    ground=np.asarray(pts.classification)==2
    x,y,z=pts.xyz[ground].T
    if not len(x):return
    lon,lat=inv.transform(x,y)
    p=enu(lon,lat,z+geoid)
    i,j=np.floor(p[:,:2]*[1,-1]+[W/2,H/2]).astype('i').T
    ok=(i>=0)&(j>=0)&(i<W)&(j<H)
    if ok.any():return (i+j*W)[ok],np.asarray(pts.intensity)[ground][ok]

def scan():
    paths=sorted(raw.glob('*.laz'))
    count=np.zeros(H*W,np.int32)
    total=np.zeros(H*W,'f')
    with ThreadPoolExecutor(4) as pool:
        n=0
        for item in pool.map(read,paths):
            if item is None:continue
            ids,values=item
            n+=1
            np.add.at(count,ids,1)
            np.add.at(total,ids,values)
    count=count.reshape(H,W)
    avg=(total.reshape(H,W)/np.maximum(count,1)).astype('f')
    valid=(count>0).astype('f')
    # Equal contribution per sampled metre prevents the deeper campus scan from
    # pulling the low-density airfield estimate over this boundary.
    def blur(x,k):return cv2.GaussianBlur(x,(0,0),k)
    cover=blur(valid,1.35)
    smooth=blur(avg,1.35)/np.maximum(cover,.001)
    # Retain individual intensities in areas with continuous support.
    weight=np.minimum(cover,.98)**3*valid
    val=smooth*(1-weight)+weight*avg
    np.savez_compressed(layers,reflectance=val.astype(np.uint16),confidence=(cover*255).astype(np.uint8))
    stats=dict(cell_m=1,files=n,ground_returns=int(count.sum()),observed_cells=int(valid.sum()),
               field_cells=W*H,quantiles=np.percentile(val[cover>.25],[1,5,15,30,50,75,90,99]).tolist(),blocks=[])
    for j in range(6):
        row=[]
        for i in range(8):
            a=count[j*512:(j+1)*512,i*512:(i+1)*512]
            row.append([round(float(a.mean()),3),round(float((a>0).mean()),3)])
        stats['blocks'].append(row)
    save_json('Results/field_scan.json',stats)
    print(stats)
    for name,value in [('Intensity',((val-4500)/145).clip(0,255)),('Support',cover*255)]:
        image=cv2.resize(value,(1536,1152),interpolation=cv2.INTER_AREA)
        cv2.imencode('.png',image.astype(np.uint8))[1].tofile(ROOT/f'Results/Field{name}.png')
if __name__=='__main__':scan()
