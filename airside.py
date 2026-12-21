"""Orthophoto review masks in FieldRGB pixels. Suppress implausible tree proxies
on aprons and around isolated field equipment. Illustrative reconstruction only.
"""
from sitegeo import ROOT,np,read_json,save_json
import cv2
zones={
    'terminal_west':[(616,381),(659,363),(690,396),(711,443),(648,474),(612,472)],
    'terminal_gates':[(690,396),(703,383),(744,397),(756,372),(775,368),(805,397),(711,443)],
    'east_utility':[(882,594),(927,551),(974,537),(991,608),(894,638)],
    'south_utility':[(783,627),(837,598),(877,600),(883,656),(795,691)],
    'north_ramp':[(1020,369),(1295,246),(1351,376),(1224,493),(1210,452),(1170,452),
                  (1153,476),(1099,493),(1081,458)],
}
def pixels(xy):
    return np.rint(xy[...,:2]*[.375,-.375]+[768,576]).astype('i')
def zone_map():
    zone=np.zeros((1152,1536),np.uint8)
    for i,poly in enumerate(zones.values(),1):
        cv2.fillPoly(zone,[np.array(poly,'i')],i)
    return zone

def zone_index(q):
    uv=pixels(q)
    ok=((uv>=0)&(uv<[1536,1152])).all(-1)
    result=np.zeros(ok.shape,np.uint8)
    x,y=uv[ok].T
    result[ok]=zone_map()[y,x]
    return result

def review():
    from canopy_review import positions,folder
    from PIL import Image
    from scipy.spatial import cKDTree
    from ground import Ground
    q,h=positions()
    idx=zone_index(q)
    base=np.load(ROOT/'Data/Lidar/district.npy',mmap_mode='r')
    mask=zone_index(base[:,:2])>0
    pts=base[mask]
    g=Ground()
    v=pts[:,2]-g.z(pts[:,:2])
    pts=pts[(v>4.4)&(pts[:,3]==1)]
    tree=cKDTree(pts[:,:2])
    img=np.array(Image.open(ROOT/'Results/FieldRGB.png').convert('RGB'))
    out=[]
    for i,(zone,poly) in enumerate(zones.items(),1):
        crop=q[idx==i,:2]
        print(zone,len(crop))
        cv2.polylines(img,[np.asarray(poly,'i')],True,(120,245,220),1)
        for p in crop:
            values=pts[tree.query_ball_point(p,7)]
            if len(values)==0:continue
            lo,hi=np.percentile(values[:,2],[10,90])
            span=float(hi-lo)
            z=float(g.z(p))
            out.append(dict(zone=zone,east=p[0],north=p[1],height=float(hi-z),span=span,samples=len(values)))
            cv2.circle(img,tuple(pixels(p)),2,(240,64,30) if span>1.4 else (235,211,60),1)
    Image.fromarray(img[240:756,584:1370]).resize((1572,1032)).save(folder/'Zones.png')
    save_json(folder/'AirsideReturns.json',out)
if __name__=='__main__':review()
