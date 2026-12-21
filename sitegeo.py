"""WGS84 geodetic lon, lat, ellipsoidal height <-> KDAB ENU meters."""
import sys,json
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.deps'))
import pyproj
A=pyproj.Transformer.from_crs(4979,4978,always_xy=True)
B=pyproj.Transformer.from_crs(4978,4979,always_xy=True)
origin=[-81.0580422,29.1799089,-17.969]
geoid=-28.369
lon,lat=np.radians(origin[:2])
s,c=np.sin,np.cos
basis=np.array([[-s(lon),c(lon),0],[-s(lat)*c(lon),-s(lat)*s(lon),c(lat)],[c(lat)*c(lon),c(lat)*s(lon),s(lat)]])
xyz=np.array(A.transform(*origin))
def enu(lon,lat,h):
    return (np.stack(A.transform(*np.broadcast_arrays(lon,lat,h)),axis=-1)-xyz)@basis.T
def llh(points):
    x=np.asarray(points)@basis+xyz
    return np.stack(B.transform(*np.moveaxis(x,-1,0)),axis=-1)
def read_json(p):
    return json.loads((ROOT/p).read_text(encoding='utf-8'))
def save_json(p,d):
    (ROOT/p).write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8')
def strip(a,b):
    p,q=enu(*a),enu(*b)
    return p,(q-p)/np.linalg.norm(q[:2]-p[:2]),np.linalg.norm(q[:2]-p[:2])
# Published end coordinates, elevations ft MSL. Offset 7L threshold by 690 ft for landing.
def end(n,w,ft):return [-81-w/60,29+n/60,ft*.3048+geoid]
runways={'07L':strip(end(10.352990,4.667263,28.3),end(11.079097,2.874928,32.7)),
         '07R':strip(end(10.561937,3.410490,28.5),end(10.783563,2.865390,32.3))}
roof_xy=[-81.04348,29.18364]
