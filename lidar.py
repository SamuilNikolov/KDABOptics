"""Read USGS Volusia Entwine tiles spanning the research park (in EPSG:3857)."""
from pathlib import Path
import sys,json, math, concurrent.futures, time
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'.deps'))
import numpy as np,requests,laspy,pyproj
base='https://s3-us-west-2.amazonaws.com/usgs-lidar-public/FL_Peninsular_Volusia_2018/'
dirpath=root/'Data'/'Lidar'
dirpath.mkdir(exist_ok=True)
def get(name):
    dest=dirpath/name.split('/')[-1]
    if not dest.exists():
        for attempt in range(3):
            try:
                r=requests.get(base+name,timeout=20)
                if r.status_code==404:return None
                r.raise_for_status()
                dest.write_bytes(r.content)
                break
            except requests.RequestException:
                if attempt==2:raise
                time.sleep(1)
    return dest
def intersect(k):
    d,i,j,h=map(int,k.split('-'))
    s=side/(2**d)
    return all(xmin+s*(idx+1)>=x-rad and xmin+s*idx<=x+rad for xmin,idx,x,rad in zip(bounds[:3],(i,j,h),(cx,cy,15),(radius,radius,55)))
def nodes(k):
    path=get('ept-hierarchy/'+k+'.json')
    if not path:return
    for node,n in json.loads(path.read_text()).items():
        if node==k and n<0:continue
        if intersect(node) and int(node.split('-')[0])<=depth:
            if n<0:yield from nodes(node)
            elif n>0:yield node
def read(k):
    path=get('ept-data/'+k+'.laz')
    if not path:return
    pts=laspy.read(path)
    xyz=pts.xyz
    ok=(abs(xyz[:,0]-cx)<radius)&(abs(xyz[:,1]-cy)<radius)
    if not ok.any():return
    x,y,z=xyz[ok].T
    lon,lat=inv.transform(x,y)
    return np.column_stack((lon,lat,z,np.asarray(pts.classification)[ok]))
if __name__=='__main__':
    bounds=json.loads((root/'Data'/'ept.json').read_text())['bounds']
    side=bounds[3]-bounds[0]
    cx,cy=pyproj.Transformer.from_crs(4326,3857,always_xy=True).transform(-81.04348,29.18364)
    inv=pyproj.Transformer.from_crs(3857,4326,always_xy=True)
    radius,depth=map(int,sys.argv[1:3])
    keys=list(nodes('0-0-0-0'))
    print('tiles',len(keys),flush=True)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        cloud=np.vstack([pts for pts in pool.map(read,keys) if pts is not None])
    np.save(dirpath/f'points_{radius}_{depth}.npy',cloud)
    print('points',len(cloud),'classes',np.unique(cloud[:,3],return_counts=True))
    roof=cloud[(abs(cloud[:,0]+81.04348)<0.000035)&(abs(cloud[:,1]-29.18364)<0.00003)]
    print('roof samples',len(roof),np.percentile(roof[:,2],[5,25,50,75,95]))
