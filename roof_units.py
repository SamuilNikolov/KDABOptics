"""Find compact elevated clusters above roof fits. Local laser evidence only."""
from sitegeo import enu,geoid,ROOT,np,read_json,save_json
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

def extract(report=None):
    scan=np.load(ROOT/'Data/Lidar/points_300_11.npy',mmap_mode='r')
    mask=(scan[:,3]==6)|(scan[:,3]==1)
    raw=scan[mask,:3]
    pos=enu(raw[:,0],raw[:,1],raw[:,2]+geoid)
    index=cKDTree(pos[:,:2])
    out=[]
    for row in report if report is not None else read_json('Results/buildings.json'):
        if 'sections' not in row:continue
        center=np.asarray(row['center'])
        p=pos[index.query_ball_point(center,np.linalg.norm(row['size'])*.5+1)]
        for j,section in enumerate(row['sections']):
            coords=(p[:,:2]-center)@np.array(section['axes']).T
            x,y=coords.T
            a,b,t,u=section['footprint']
            sa,sb,off,d=section['plane']
            dz=p[:,2]-(sa*x+sb*y+off+d*abs(y-(section['ridge'] or 0)))
            choose=(x>a+.55)&(x<b-.55)&(y>t+.55)&(y<u-.55)&(dz>.19)&(dz<2.6)
            pts=coords[choose]
            h=dz[choose]
            if len(h)<5:continue
            tree=cKDTree(pts)
            edges=tree.query_pairs(.55,output_type='ndarray')
            matrix=coo_matrix((np.ones(len(edges)),edges.T),shape=(len(h),len(h)))
            count,labels=connected_components(matrix,directed=False)
            for label in range(count):
                m=labels==label
                if m.sum()<6:continue
                box=pts[m]
                low,high=np.percentile(box,[3,97],axis=0)
                width=high-low+.26
                med=float(np.median(h[m]))
                top=float(np.percentile(h[m],83))
                if min(width)<.35 or max(width)>7.5 or med<.235:continue
                xy=(high+low)/2
                spread=float(np.percentile(h[m],90)-np.percentile(h[m],10))
                if m.sum()<18 or spread>.25 or max(width)>3.5:continue
                assert xy[0]-width[0]*.5>a and xy[0]+width[0]*.5<b
                assert xy[1]-width[1]*.5>t and xy[1]+width[1]*.5<u
                out.append(dict(parcel=row['id'],section=j,center=xy.tolist(),size=width.tolist(),
                           points=int(m.sum()),median_m=med,top_m=top,spread_m=spread))
                print(row['id'],j,m.sum(),xy.round(1),width.round(2),round(med,2),round(top,2),round(spread,2))
    (ROOT/'Results/Architecture').mkdir(exist_ok=True,parents=True)
    save_json('Results/Architecture/raised.json',out)
    return out

def add_units(result,report,patch):
    from detail import Mesh
    items=extract(report)
    for item in items:
        row=report[item['parcel']]
        section=row['sections'][item['section']]
        m=Mesh()
        x,y=item['center']
        w,h=item['size']
        a,b,z,d=section['plane']
        def roof(X,Y):return a*X+b*Y+z+d*abs(Y-(section['ridge'] or 0))
        base=roof(x,y)
        top=base+item['top_m']
        lo=base-.24
        def block(p,q,r,s,l,k,c,shade):
            assert q>p and s>r and k>l
            m.block(p,q,r,s,l,k,patch[c],patch[shade])
        block(x-w/2-.04,x+w/2+.04,y-h/2-.04,y+h/2+.04,lo,base+.074,'steel','lead')
        block(x-w/2,x+w/2,y-h/2,y+h/2,base+.071,top-.05,'steel','vent')
        block(x-w/2-.06,x+w/2+.06,y-h/2-.06,y+h/2+.06,top-.05,top,'light','gutter')
        if item['median_m']>.65:
            r=min(w,h)*.38
            block(x-r,x+r,y-r,y+r,top,top+.014,'fan','dark')
            for cx in (x-w/2,x,x+w/2):
                for cy in (y-h/2,y+h/2):
                    block(cx-.035,cx+.035,cy-.04,cy+.04,base+.02,top-.046,'trim','light')
        vertices=np.asarray(m.verts)
        vertices[:,:2]=vertices[:,:2]@np.array(section['axes'])+row['center']
        item.update(first=len(result.verts),top=top)
        result.faces.extend(np.asarray(m.faces)+len(result.verts))
        result.verts.extend(vertices)
        result.uv.extend(m.uv)
        item.update(last=len(result.verts))
    save_json('Results/Architecture/units.json',items)
if __name__=='__main__':extract()
