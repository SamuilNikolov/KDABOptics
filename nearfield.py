"""MicaPlex treeline and linear obstructions from local height returns.
Pole stations and branch forms are illustrative, not surveyed infrastructure.
"""
from sitegeo import *
import cv2

def spray_atlas():
    """Free-standing twig masses have transparent edges on all four sides."""
    n=384
    rng=np.random.default_rng(517)
    result=np.zeros((n*4,n*4,4),np.uint8)
    Y,X=np.mgrid[-1.:1.:complex(n),-1.:1.:complex(n)]
    for i in range(16):
        target=result[i//4*n:(i//4+1)*n,i%4*n:(i%4+1)*n]
        def noise(k):
            return cv2.resize(rng.standard_normal((k,k),dtype='f'),(n,n),interpolation=cv2.INTER_CUBIC)
        fine=noise(173)
        clumps=noise(29)
        bends=noise(8)
        radial=np.hypot(X,Y)
        lobes=noise(14)
        d=radial-.092*bends-.076*clumps-.071*fine-.085*lobes
        mask=(d<.695)&(clumps+.91*fine+.33*lobes>-1.47)&(radial<.977)
        target[:,:,3]=mask*255
        shade=(np.array([[65,100,78],[54,90,65],[62,109,83],[52,96,74]])[i%4]
            +(-Y*12+bends*9+lobes*15+clumps*15+fine*17+noise(310)*10)[:,:,None])
        target[:,:,:3]=shade.clip(22,196).astype('uint8')
    return result

def crown_surfaces(blades,leaf_uv):
    """Bend each spray around a small dome with continuous shading.
    Vertex normals point through the local leaf mass. No camera-facing rotation.
    """
    quad=np.asarray(blades).reshape(-1,4,3)
    corners=np.asarray(leaf_uv).reshape(-1,4,2)
    center=quad.mean(axis=1)
    width=(quad[:,1]-quad[:,0])*.5
    height=(quad[:,3]-quad[:,0])*.5
    def unit(q):return q/np.maximum(1e-10,np.linalg.norm(q,axis=-1,keepdims=True))
    normal=unit(np.cross(width,height))
    span=np.minimum(np.linalg.norm(width,axis=1),np.linalg.norm(height,axis=1))
    i,j=np.meshgrid(np.arange(-1,2),np.arange(-1,2))
    i=i.reshape(1,-1,1)
    j=j.reshape(1,-1,1)
    uv=corners.mean(axis=1)[:,None,:]+.5*((corners[:,1]-corners[:,0])[:,None,:]*i+
                                           (corners[:,3]-corners[:,0])[:,None,:]*j)
    depth=(.29-.24*(i*i+j*j))*span[:,None,None]
    xyz=center[:,None,:]+width[:,None,:]*i+height[:,None,:]*j+normal[:,None,:]*depth
    normals=unit(normal[:,None,:]+.72*(unit(width)[:,None,:]*i+unit(height)[:,None,:]*j)+[0,0,.26])
    faces=np.array([[0,1,4],[0,4,3],[1,2,4],[2,5,4],[3,4,6],[4,7,6],[4,5,8],[4,8,7]])
    triangles=faces[None]+9*np.arange(len(center))[:,None,None]
    return xyz.reshape(-1,3),triangles.reshape(-1,3),uv.reshape(-1,2),normals.reshape(-1,3)

def make(glb,cam,x,y,h,w,z,other):
    sites=np.column_stack(((x-1080)/4,(1080-y)/4))
    a,b=sites.T
    # These narrow lines have clear spanwise sag and were erroneously classified
    # as a line of trees by the neighbourhood height maxima.
    lines=(abs(a+.031*b-118)<2.3)&(b<150)
    lines|=(abs(b-.53*a-43)<2.6)&(a>-56)&(a<143)
    lines|=(abs(b-.72*a-35)<2.5)&(a>161)
    lines|=(abs(a+.31*b+298.5)<2.2)&(a<-213)
    lines|=(abs(a+.31*b+283)<2.2)&(a<-197)
    keep=~lines
    sites,h,w,z=sites[keep],h[keep],w[keep],z[keep]
    rng=np.random.default_rng(70696)
    u=np.array([0.,0.,1.])
    solid=[];indices=[];colours=[]
    blades=[];leaf_uv=[]
    def branch(p,q,r,s0,material=0,n=5):
        axis=q-p
        axis/=np.linalg.norm(axis)
        v=np.cross(axis,[0,1,0] if abs(axis[1])<.9 else [1,0,0])
        v/=np.linalg.norm(v)
        arc=np.arange(n)*2*np.pi/n
        ring=np.outer(c(arc),v)+np.outer(s(arc),np.cross(axis,v))
        start=len(solid)
        solid.extend(p+ring*r);solid.extend(q+ring*s0)
        for i in range(n):
            a=start+i;b=start+(i+1)%n
            indices.extend([(a,b,b+n),(a,b+n,a+n)])
        colours.extend([(material+.5)/4]*n*2)
    def cluster(center,width,height,phi,tilt,k):
        # Each small cutout occupies one side of a crown, oriented in 3D.
        axis=np.array([c(phi),s(phi),0.])
        side=np.cross(axis,u)
        along=height*(u*c(tilt)+side*s(tilt))
        offset=axis*width
        blades.extend([center-offset-along,center+offset-along,center+offset+along,center-offset+along])
        # Avoid showing the source trunk on isolated lobes.
        leaf_uv.extend((np.array([k%4,k//4])+[[.01,.99],[.99,.99],[.99,.01],[.01,.01]])/4)
    for pos,H,R,base in zip(sites,h,w,z):
        root=np.r_[pos,base]
        joint=root+u*(H*.42)+np.r_[rng.uniform(-.15,.15,2),0.]
        stem=.035+.008*H
        branch(root-u*.92,joint,stem*1.27,stem,n=7)
        branch(joint,root+u*H*.87,stem,.01)
        tint=int(rng.integers(4))
        for layer in range(3):
            count=[8,8,5][layer]
            for i in range(count):
                phi=(i+rng.uniform(-.2,.2))*np.pi*2/count+layer*1.23
                horiz=np.array([c(phi),s(phi),0.])
                radius=R*rng.uniform(.44,.79)*[1.,.90,.58][layer]
                height=[.59,.737,.86][layer]+rng.uniform(-.04,.04)
                p=root+radius*horiz+u*H*height
                if layer==0:branch(joint,p,stem*.51,.011,n=4)
                size=rng.uniform(.47,.75)*R
                k=int((4*tint+rng.integers(0,7))%16)
                tilt=[-.04,-.38,-.79][layer]
                cluster(p,size,H*rng.uniform(.099,.151),phi+1.57+rng.uniform(-.36,.36),tilt+rng.uniform(-.24,.24),k)
                cluster(p,size*.93,H*.121,phi+(.41 if i%2 else 2.73)+rng.uniform(-.26,.26),rng.uniform(-1.18,-.12),k)
        # Top cap for higher elevation views.
        cluster(root+u*H*.881,.51*R,.49*R,rng.uniform(0,6.28),-.96,tint*4)

    # Heights are local Z. Measured upper envelope, resampled at 2m intervals
    # along the two dominant line directions. Small lateral and lower strands
    # approximate the return clusters. Pole positions estimated from local maxima.
    yy,xx=np.nonzero(other>3.)
    vals=other[yy,xx]
    east,north=(xx-1080)/4,(1080-yy)/4
    strands=[]
    for k,(first,last,poles) in enumerate([(-246,132,[-246,-210,-160,-90,-73,-13,35,86,131]),
                                         (-56,132,[-56,-34,4,47,115,132])]):
        if k==0:
            station=north;offset=east+.031*north-118
            def at(t,d,v):return np.array([118.-.031*t+d,t,v])
        else:
            station=east;offset=north-.53*east-43.
            def at(t,d,v):return np.array([t,.53*t+43.+d,v])
        support=(np.abs(offset)<(1.44 if not k else 1.95))&(vals<14)
        ax=station[support];elev=vals[support]
        positions=np.arange(first,last+1,2)
        values=np.array([np.quantile(elev[abs(ax-i)<=1.8],.97) if (abs(ax-i)<=1.8).any() else np.nan for i in positions])
        good=np.isfinite(values)
        values=np.interp(positions,positions[good],values[good])
        values=cv2.medianBlur(values.astype('f')[:,None],3).ravel()
        values=cv2.GaussianBlur(values[:,None],(1,5),1).ravel()
        heights=np.interp(poles,positions,values)
        for t,v in zip(poles,heights):
            branch(at(t,0,-4),at(t,0,v+.15),.19,.115,1,8)
            branch(at(t,-1.08,v-.94),at(t,1.08,v-.94),.066,.066,1,4)
        for offset,dz in [(0,0),(-.75,-.91),(.75,-.91),(-.12,-3.9)]:
            points=[at(t,offset,v+dz) for t,v in zip(positions,values)]
            for p,q in zip(points,points[1:]):branch(p,q,.017,.017,2,3)
        strands.append(dict(samples=len(positions),poles=poles,height_range=[float(values.min()),float(values.max())]))
    texture=np.zeros((64,256,3),np.uint8)
    for i,value in enumerate([[43,54,61],[107,113,117],[42,42,42],[82,100,95]]):
        texture[:,64*i:64*(i+1)]=value
    pos=np.array(solid)+cam*[1,1,0]
    solid_tile=glb('branches.glb',pos,np.array(indices),np.stack([colours,np.full(len(colours),.5)],1),texture)
    pts,faces,uv,normals=crown_surfaces(blades,leaf_uv)
    # Constrain topmost vertices to the inferred height at each laser return.
    trees=pts.reshape(len(h),43*9,3)
    pivot=(z+.41*h)[:,None]
    scale=((z+h)-pivot[:,0])/(trees[:,:,2].max(1)-pivot[:,0])
    assert np.all((scale>.62)&(scale<1.15))
    trees[:,:,2]=pivot+(trees[:,:,2]-pivot)*scale[:,None]
    normal_field=normals.reshape(len(h),43*9,3)
    normal_field[:,:,2]/=scale[:,None]
    normals/=np.linalg.norm(normals,axis=1,keepdims=True)
    leafy=glb('canopy.glb',pts+cam*[1,1,0],faces,uv,spray_atlas(),normals)
    report=dict(candidates=len(x),linear_exclusions=int(lines.sum()),crowns=int(keep.sum()),strands=strands,
        wood_triangles=len(indices),leaf_triangles=faces.size//3,
        top_error_m=float(abs(trees[:,:,2].max(1)-(z+h)).max()),
        method='3DEP maxima with line exclusions. Approximate branches and cables. Faceted leaf domes with smoothly varying normals and masked edges.')
    save_json('Results/vegetation.json',report)
    print(report)
    return [solid_tile,leafy]
