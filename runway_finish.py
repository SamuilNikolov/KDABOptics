"""Build thin, terrain-conforming striping to preserve paint at long grazing angles.
Uses only the local survey, runway reference frames and synthetic pavement layout.
"""
from sitegeo import ROOT,read_json,save_json,np
from runway_view import runway_frame
from pavement import SPECS,GLYPHS,path
from ground import Ground
from audit_tiles import inspect
import tiles,cv2,shapely as sh
base=tiles.out
dest=base/'Finish'
log=ROOT/'Results/Overnight'
class Draper:
    def __init__(self):
        self.g=Ground()
        q=self.g.grid
        self.tri=np.vstack([np.stack([q[:-1,:-1],q[1:,:-1],q[:-1,1:]],2).reshape(-1,3,3),
                            np.stack([q[1:,1:],q[:-1,1:],q[1:,:-1]],2).reshape(-1,3,3)])
        cent=self.tri[:,:,:2].mean(1)
        self.tri=self.tri[(cent[:,0]>-2190)&(cent[:,0]<1230)&(abs(cent[:,1])<1150)]
        self.facets=sh.polygons(self.tri[:,:,:2])
        self.index=sh.STRtree(self.facets)
        self.rng=np.random.default_rng(3245)
        self.shapes=[];self.kinds=[]
    def line(self,points,width,tone=0):
        self.add(sh.LineString(points).buffer(width*.5,cap_style='flat',join_style='bevel'),tone)
    def add(self,polygon,tone):
        self.shapes.append(polygon);self.kinds.append(tone)
    def rect(self,a,b,x,y,tone=0):self.add(sh.box(min(a,b),min(x,y),max(a,b),max(x,y)),tone)
    def paint(self,rw):
        p,v,r,L=runway_frame(rw)
        jet=rw=='07L'
        _,_,_,_,w,(a,b),half=SPECS[rw]
        start=210.312 if jet else 0.
        first=start+(122 if jet else 81)
        last=L-(122 if jet else 81)
        dash=(last-first)/(round((last-first)/60.96)-.6)
        wid=.45 if jet else .21
        for x in np.arange(first,last-.1,dash):self.rect(x,min(x+.6*dash,last),-wid,wid)
        if jet:
            for sign,links in [(-1,[a,b,281,930,1040,1449,1729,2584,2921,3045,2720,2114,2292]),(1,[930,1040,1449,1729,2584,2720,2921,3045])]:
                y=sign*(half-.48)
                startline=0.
                for k in sorted(set(links)):
                    if k-15>startline:self.rect(startline,k-15,y-.385,y+.385)
                    startline=k+15
                if L>startline:self.rect(startline,L,y-.385,y+.385)
            self.rect(start-3.05,start,-half,half)
            for i in (19,80,141):
                self.line([(i,0),(i+22,0)],.45)
                self.line([(i+16,-1.25),(i+22,0),(i+16,1.25)],.74)
        for end,d,ident in [(start,1,'7L' if jet else '7R'),(L,-1,'25R' if jet else '25L')]:
            def bar(m,n,y,z):
                self.rect(end+d*m,end+d*n,d*y,d*z)
            if jet:
                for side in [-1,1]:
                    for i in range(6):
                        y=side*(1.81+i*3.55);bar(6,51.7,y,y+side*1.74)
                    for m,n in [(1,3),(3,2),(4,2),(5,1),(6,1)]:
                        for i in range(n):
                            y=side*(11.2+i*2.74);bar(m*152.4,m*152.4+22.86,y,y+side*1.66)
                    bar(304.8,350.52,side*8.98,side*15.04)
            for k,g in enumerate(ident):
                letter=k==len(ident)-1
                cross=0 if letter or len(ident)==2 else -5.7+11.4*k
                shift=(66 if jet else 22)+(0 if letter else 28)
                for glyph in GLYPHS[g]:
                    self.line([(end+d*(shift+17.2*v1),d*(cross+7.2*(u-.5))) for u,v1 in glyph],1.84)
            for _ in range(95 if jet else 34):
                pos=self.rng.normal(365 if jet else 145,92 if jet else 42)
                if pos<65:continue
                drift=self.rng.normal(0,.78 if jet else .48)
                length=self.rng.uniform(9,92 if jet else 39)
                for side in (-1,1):
                    offset=drift+side*(3.38 if jet else 1.2)
                    self.line([(end+d*pos,offset),(end+d*(pos+length),offset+self.rng.normal(0,.19))],self.rng.uniform(.11,.31 if jet else .18),2)
        lane=22.9 if jet else 10.7
        for k in ([281,930,1040,1449,1729,2584,2921,3045] if jet else [215,557,807,883]):
            self.line([(k,-w),(k,-half-1)],.16,1)
            for i in [0,1]:
                y=-w*.62-.9+i*.6
                self.rect(k-lane*.5,k+lane*.5,y-.065,y+.065,1)
        self.line(path(rw),.16,1)
        kinds=np.array(self.kinds)
        geoms=np.array(self.shapes)
        rows=[];tags=[]
        white=sh.union_all(geoms[kinds==0])
        for i in [0,1,2]:
            shape=sh.union_all(geoms[kinds==i])
            if i:shape=sh.difference(shape,white)
            parts=sh.get_parts(sh.transform(shape,lambda xy:p+xy@np.stack([v,r])))
            src,idx=self.index.query(parts,predicate='intersects')
            clipped=sh.intersection(parts[src],self.facets[idx])
            pieces=sh.get_parts(sh.constrained_delaunay_triangles(clipped))
            xyz=sh.get_coordinates(pieces).reshape(-1,4,2)[:,:3]
            area=sh.area(pieces)
            ok=area>2e-5
            assert abs(area.sum()-shape.area)<.05,(i,area.sum(),shape.area)
            rows.append(xyz[ok]);tags.append(np.full(ok.sum(),i))
        tri=np.vstack(rows);tone=np.concatenate(tags)
        # Preserve the original local facets by sampling each vertex after
        # clipping. No crossing between the two triangles of a DEM cell.
        tri=tri.copy()
        xy=tri.reshape(-1,2)
        h,norm=self.g.sample(xy)
        thickness=np.array([.004,.003,.0018])[tone]
        pts=np.c_[xy,h+thickness.repeat(3)]
        centers=tri.mean(1)
        zc=self.g.z(centers)
        worst=np.max(abs(zc+thickness-pts[:,2].reshape(-1,3).mean(1)))
        assert worst<.0008,worst
        faces=np.arange(len(pts)).reshape(-1,3)
        a1,a2=(tri[:,1]-tri[:,0]).T;b1,b2=(tri[:,2]-tri[:,0]).T
        ix=a1*b2<a2*b1
        faces[ix]=faces[ix,::-1]
        # UVs live within three large swatches. The raster edge of paint
        # stays geometric even after the material's mip levels average out.
        tex=np.zeros((1024,1024,3),np.uint8)
        for i,color in enumerate([[147,154,158],[27,113,151],[52,55,58],[53,55,59]]):
            y,x=divmod(i,2)
            wear=cv2.resize(self.rng.normal(0,4,(64,14)).astype('f'),(512,512),interpolation=cv2.INTER_CUBIC)
            age=wear+self.rng.normal(0,4,(512,512))
            tex[y*512:y*512+512,x*512:x*512+512]=np.clip(np.array(color)+age[:,:,None],0,255)
        uv=np.stack([tone%2,tone//2],1).repeat(3,0)*.5+.25+np.sin((xy-p)@np.stack([v,r],1)*[.08,.26])*.16
        node=tiles.glb('paint_'+rw+'.glb',pts,faces,uv,tex,norm)
        node['content']['uri']='Finish/'+node['content']['uri']
        restored=inspect(base/node['content']['uri'])[0]
        assert np.max(abs(restored-pts))<.0002
        self.shapes=[];self.kinds=[]
        return node,dict(triangles=len(tri),max_center_height_error_mm=worst*1000,paint_offset_mm=[4,3,1.8])
def build():
    dest.mkdir(exist_ok=True)
    o=tiles.out
    manifest=read_json(base/'Hybrid.json')
    data={}
    try:
        tiles.out=dest
        site=Draper()
        for rw in ['07L','07R']:
            tile,data[rw]=site.paint(rw)
            manifest['root']['children'].append(tile)
    finally:tiles.out=o
    print(data)
    save_json(log/'Paint.json',data)
    save_json(base/'RunwayLab.json',manifest)
if __name__=='__main__':build()
