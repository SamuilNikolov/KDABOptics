"""Illustrative light anchors on the actual local FlightGear derivative mesh.
Choose each wing's leading edge by intersecting mesh edges at a body station.
FlightGear source frame here is aft, starboard, up relative to ground datum.
These are approximate fixture placements, not a validated lighting model.
"""
import numpy as np
import json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
# tip at base of winglet, inboard forward lamp, and crown or tail station
stations={'B739':(17.07,2.75,-1.3),'A320neo':(17.27,3.15,-1.1),
 'C172P':(5.46,3.8,3.68),'DA42':(6.69,4.94,-.92),'DA62':(7.23,4.75,-.93)}
def edges(key):
    p=root/f'SourceAssets/Articulated/{key}/{key}_Body.obj'
    meta=json.loads((root/'Data/articulation.json').read_text())[key]['parts']['Body']
    obj=p.read_text()
    assert hashlib.sha256(obj.encode()).hexdigest()==meta['sha256']
    lines=obj.splitlines()
    verts=np.array([s.split()[1:4] for s in lines if s.startswith('v ')],float)/100
    fs=[[int(w.split('/')[0])-1 for w in s.split()[1:]] for s in lines if s.startswith('f ')]
    assert len(fs)==meta['faces']
    ij=np.array([(row[k-1],v) for row in fs for k,v in enumerate(row)])
    return verts[ij[:,0]],verts[ij[:,1]]
def section(edge,axis,d):
    a,b=edge
    u,v=a[:,axis],b[:,axis]
    sel=((u<=d)&(v>d))|((v<=d)&(u>d))
    a,b=a[sel],b[sel]
    t=((d-a[:,axis])/(b[:,axis]-a[:,axis]))[:,None]
    p=a+(b-a)*t
    assert len(p) and abs(p[:,axis]-d).max()<1e-6
    return p

def anchors(key):
    tip,front,station=stations[key]
    edge=edges(key)
    points={}
    for name,y in [('tip',tip),('front',front)]:
        wings=[]
        for sign in [1,-1]:
            p=section(edge,1,sign*y)
            wings.append(p[p[:,0].argmin()])
        a,b=wings
        assert np.linalg.norm(a-b*[1,-1,1])<.16
        points[name+'R']=a
        points[name+'L']=b
        print(key,name,a.round(3),'mirror error',round(np.linalg.norm(a-b*[1,-1,1]),4))
    p=section(edge,0,station)
    crown=p[p[:,2].argmax()]
    # No beacon on the Diamond cockpit glazing.
    points['beacon']=None if key.startswith('DA') else crown
    print(key,'beacon',crown.round(3))
    return points

def write():
    data={name:anchors(name) for name in stations}
    lines=['// Generated with lamp_stations.py, metres forward, starboard and up.',
        '// 0/1 starboard/port tips, 2/3 forward fixtures, 4 crown.',
        'float3 LightAnchor(float bodyM, uint lamp) {']
    for k,threshold in [('B739',40),('A320neo',30),('DA62',9),('DA42',8.4),('C172P',0)]:
        lines.append(f'    if(bodyM>{threshold:.1f}f) {{')
        for i,n in enumerate(['tipR','tipL','frontR','frontL','beacon']):
            p=data[k][n]
            if p is None:continue
            assert np.isfinite(p).all() and p[2]>.8
            x,y,z=p*[-1,1,1]
            lines.append(f'        if(lamp=={i}u) return float3({x:.5f},{y:.5f},{z:.5f});')
        lines.append('        return 0.;')
        lines.append('    }')
    lines+=['    return 0.;','}']
    (root/'ShaderLab/LightAnchors.ush').write_text('\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':write()
