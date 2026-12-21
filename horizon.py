"""Stitch the existing inner 513² mesh boundary to a wider National Map terrain collar."""
from sitegeo import ROOT,read_json,save_json,np,geoid,llh,enu,pyproj
from ground import Ground
from PIL import Image
import cv2

def context(glb):
    src=ROOT/'Data/USGS'
    west,south,east,north=read_json(src/'context.json')['bbox3857']
    forward=pyproj.Transformer.from_crs(4326,3857,always_xy=True)
    inverse=pyproj.Transformer.from_crs(3857,4326,always_xy=True)
    tex=np.asarray(Image.open(src/'context.jpg').convert('RGB'))[:,:,::-1].copy()
    # The USGS export ends offshore in the Atlantic with blank white rectangles.
    y,x=np.indices(tex.shape[:2],dtype='f')
    distance=(x-.432*y-1170.)
    blend=np.clip((distance-5)/160.,0,1)
    missing=(tex.min(2)>240)&(distance>45)
    blend[missing]=1
    tex=np.clip((1-blend[:,:,None])*tex+blend[:,:,None]*[119,105,73],0,255).astype('uint8')
    Image.fromarray(tex[:,:,::-1]).resize((640,640)).save(ROOT/'Results/Horizon.png')
    img=Image.open(src/'context.tif')
    assert np.allclose(img.tag_v2[33922][3:5],[west,north],atol=.01,rtol=0)
    assert abs(img.tag_v2[33550][0]*img.width-(east-west))<.01
    z=np.asarray(img).copy()
    # Pixels in the far offshore DEM blocks include undefined floating point data.
    yy,xx=np.indices(z.shape)
    offshore=xx-.432*yy>282
    invalid=(~np.isfinite(z))|(z>90)|(z<-8)
    assert (invalid&~offshore).sum()==0
    z[offshore]=0
    grid=Ground().grid
    # Clockwise around the hole, preserving every inner edge and corner exactly.
    perimeter=np.vstack([grid[0,:-1],grid[:-1,-1],grid[-1,:0:-1],grid[:0:-1,0]])
    a,b,_=llh(perimeter).T
    inner=np.asarray(forward.transform(a,b)).T
    corners=np.array([[west,north],[east,north],[east,south],[west,south]])
    outer=np.vstack([np.linspace(p,q,512,endpoint=False) for p,q in zip(corners,np.roll(corners,-1,axis=0))])
    beta=np.linspace(0,1,129)[:,None,None]
    xy=(1-beta)*inner+beta*outer
    uv=(xy-[west,north])/[east-west,south-north]
    h=cv2.remap(z,(uv[:,:,0]*513-.5).astype('f'),(uv[:,:,1]*513-.5).astype('f'),
                cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    lon,lat=inverse.transform(xy[:,:,0],xy[:,:,1])
    vertices=enu(lon,lat,h+geoid)
    gap=vertices[0]-perimeter
    vertices-=gap*np.maximum(0.,1-beta*48.)
    vertices[0]=perimeter
    w=len(inner)
    a=np.arange(w*128)
    b=np.where(a%w==w-1,a-w+1,a+1)
    faces=np.vstack([np.stack([a,b,a+w],1),np.stack([b,b+w,a+w],1)])
    v=vertices.reshape(-1,3)
    normal=np.cross(v[faces[:,1]]-v[faces[:,0]],v[faces[:,2]]-v[faces[:,0]])
    assert np.all(normal[:,2]>0)
    assert np.all(np.isfinite(v)) and v[:,2].min()>-100 and v[:,2].max()<100
    from flight import Fleet
    fleet=Fleet()
    limits=vertices[-1,:,[0,1]].T
    margin=min(min(float(np.min(t[:,:2].min(0)-limits.min(0))),float(np.min(limits.max(0)-t[:,:2].max(0)))) for t in fleet.tracks.values())
    assert margin>4000
    stats=dict(seam_vertices=w,max_gap_after_m=float(np.max(abs(vertices[0]-perimeter))),
        p95_prior_height_diff_m=float(np.percentile(abs(gap[:,2]),95)),triangles=len(faces),
        xy_min=limits.min(0).tolist(),xy_max=limits.max(0).tolist(),approx_fleet_border_clearance_m=margin,
        synthesized_ocean_pixels=int((blend>0).sum()),offshore_invalid_dem_cells=int(invalid.sum()))
    save_json('Results/horizon.json',stats);print(stats)
    return glb('horizon.glb',v,faces,uv.reshape(-1,2),tex)

if __name__=='__main__':
    from tiles import glb
    save_json('Results/horizon_tile.json',context(glb))
