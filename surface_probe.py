"""Identify local architecture surfaces in a calibrated view, using only the local meshes."""
from night_report import ROOT,read,export
from optics import np,lens_from_record
from hybrid_site import base
import struct,json
def parts(path):
    buf=path.read_bytes()
    n=struct.unpack_from('<I',buf,12)[0]
    obj=json.loads(buf[20:20+n])
    def get(i,cols):
        a=obj['accessors'][i]
        v=obj['bufferViews'][a['bufferView']]
        return np.frombuffer(buf,dtype={5126:'<f4',5125:'<u4'}[a['componentType']],count=a['count'],offset=28+n+v['byteOffset']).reshape(-1,cols) if cols==1 else np.frombuffer(buf,dtype='<f4',offset=28+n+v['byteOffset'],count=a['count']*cols).reshape(-1,cols)
    for index,k in enumerate(obj['meshes'][0]['primitives']):
        p=get(k['attributes']['POSITION'],3)[:,[0,2,1]]*[1,-1,1]
        uv=get(k['attributes']['TEXCOORD_0'],2)
        yield index,p,get(k['indices'],1).reshape(-1,3),uv
def probe():
    r=read(ROOT/'F_close_3/01_DA42_rotate/trial.json')
    lens=lens_from_record(dict(cameras=r['lenses'],edge=r['edge']),0,True)
    xy=np.array([(x,y) for x in (340,675,960,1190) for y in (135,385,480,525,600,660,709)])
    rays,_=lens.rays(xy)
    hits={}
    for tag in ('park','facilities','landmarks','neighborhoods','micaplex','forecourt','fixtures'):
        for k,p,tri,uv in parts(base/'Hybrid'/(tag+'.glb')):
            local=p-lens.eye
            z=local@lens.R[0]
            select=(z[tri].max(1)>0)
            for j,v in enumerate([lens.R[1],lens.R[2]]):
                s=local@v
                select&=((s-.065*z)[tri].min(1)<0)&((s+.065*z)[tri].max(1)>0)
            if not select.any():continue
            f=tri[select]
            q=local[f]
            a=q[:,0];u=q[:,1]-a;v=q[:,2]-a
            n=np.cross(u,v)
            for point,ray in zip(xy,rays):
                dot=n@ray
                dot[np.abs(dot)<1.e-10]=np.nan
                dist=np.einsum('ij,ij->i',a,n)/dot
                x=np.cross(a,v)@ray/-dot
                y=np.cross(u,a)@ray/-dot
                valid=np.flatnonzero((dist>0)&(x>=0)&(y>=0)&(x+y<=1))
                if not len(valid):continue
                j=valid[np.argmin(dist[valid])]
                if dist[j]>=hits.get(tuple(point),{}).get('m',1e8):continue
                tex=np.array([1-x[j]-y[j],x[j],y[j]])@uv[f[j]]
                hits[tuple(point)]=dict(x=point[0],y=point[1],tile=tag,m=round(dist[j],2),group=k,
                     u=round(tex[0],4),v=round(tex[1],4),normal_z=round(abs(n[j,2])/np.linalg.norm(n[j]),3))
    rows=[hits[p] for p in sorted(hits)]
    export('architecture.csv',rows)
    return rows
if __name__=='__main__':
    for row in probe():print(*row.values())
