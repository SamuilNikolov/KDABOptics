"""Bounded free USGS input cache, restricted to the Daytona test scene."""
from sitegeo import ROOT,origin,enu,geoid,pyproj,np,save_json,read_json
import lidar as ept
import concurrent.futures,collections,sys,time,requests,io
from PIL import Image
proj=pyproj.Transformer.from_crs(4326,3857,always_xy=True)
cx,cy=proj.transform(*origin[:2])
folder=ROOT/'Data/USGS'
def district():
    ept.cx,ept.cy=cx,cy
    ept.bounds=read_json('Data/ept.json')['bounds']
    ept.side=ept.bounds[3]-ept.bounds[0]
    ept.radius,ept.depth=3030,8
    ept.inv=pyproj.Transformer.from_crs(3857,4326,always_xy=True)
    keys=sorted(set(ept.nodes('0-0-0-0')))
    print('EPT nodes',len(keys),flush=True)
    assert 20<len(keys)<500
    def subset(key):
        data=ept.read(key)
        if data is None:return None
        mask=(data[:,3]==6)|(data[:,3]==1)
        b=data[mask]
        pts=enu(b[:,0],b[:,1],b[:,2]+geoid)
        return np.column_stack((pts,b[:,3])).astype('f')
    groups=[]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for i,g in enumerate(pool.map(subset,keys)):
            if g is not None:groups.append(g)
            if (i+1)%40==0:print(i+1,flush=True)
    points=np.vstack(groups)
    np.save(ept.dirpath/'district.npy',points)
    save_json(ept.dirpath/'district.json',dict(source=ept.base,nodes=keys,center=[cx,cy],radius=3030,depth=8,
        format='ENU metres plus LAS class, float32',points=len(points),building_returns=int(np.sum(points[:,3]==6))))
    print('points',len(points),'building',np.sum(points[:,3]==6),flush=True)
def context():
    d=17000
    bounds=[cx-d,cy-d,cx+d,cy+d]
    base='https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/export'
    elevation='https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage'
    record=dict(bbox3857=bounds)
    for name,url,sz,fmt,params in [('context.tif',elevation,513,'tiff',dict(pixelType='F32',interpolation='RSP_BilinearInterpolation')),
                                   ('context.jpg',base,2048,'jpg',dict(transparent='false'))]:
        dest=folder/name
        q=dict(bbox=','.join(map(str,bounds)),bboxSR=3857,imageSR=3857,size=f'{sz},{sz}',f='image',format=fmt,**params)
        record[name]=requests.Request('GET',url,params=q).prepare().url
        if not dest.exists():
            response=requests.get(url,params=q,timeout=60)
            response.raise_for_status()
            img=Image.open(io.BytesIO(response.content))
            assert img.size==(sz,sz)
            arr=np.asarray(img)
            if fmt=='tiff':
                good=np.isfinite(arr)&(arr>-20)&(arr<150)
                print('valid elevation fraction',good.mean(),'mode',img.mode,flush=True)
                assert img.mode=='F' and good.mean()>.40 and np.std(arr[good])>1
            else:assert np.isfinite(arr).all() and np.std(arr)>1
            dest.write_bytes(response.content)
            print(name,len(response.content),flush=True)
        save_json(folder/'context.json',record)
if __name__=='__main__':
    if sys.argv[1]=='district':district()
    elif sys.argv[1]=='context':context()
    else:raise ValueError('choose district or context')
