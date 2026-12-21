"""Deterministic initial scene. All positions are on synthetic trajectories."""
from sitegeo import *
rig=read_json('Data/rig.json')
mount=[*rig['mount_lon_lat'],rig['roof_msl_m']+rig['mast_m']+geoid]
models={'C172P':('C172P/C172P',[8.2042,10.9728,2.6797]),'DA42':('DA42VI/DA42VI_Proxy',[8.56,13.55,2.49]),
        'DA62':('DA62/DA52_Prototype_Mock',[9.2,14.6,2.82]),'A320neo':('A320neo/A320neo',[37.57,35.8,11.76]),
        'B739':('B737_900ER/B737_900ER',[42.1,35.8,12.5])}
def snapshot():
    p,d,length=runways['07L']
    a,b,l=runways['07R']
    poses={'C172P':(a+b*(l+280)+[0,0,68],65,6,0),'DA42':(a+b*450+[0,0,26],65,5,0),
           'DA62':(p+d*2100+[0,550,310],245,1,-12),'A320neo':(p+d*(length+190)+[0,0,51],65,8,0),
           'B739':(p+d*(-530)+[0,0,68],65,2,0)}
    return [dict(id=k,mesh='/Game/Aircraft/'+models[k][0],dimensions=models[k][1],llh=llh(x).tolist(),heading=h,pitch=r,roll=t) for k,(x,h,r,t) in poses.items()]
if __name__=='__main__':
    save_json('Data/scene.json',dict(origin=origin,mount=mount,aircraft=snapshot(),check_esu_cm=(enu(*mount)*[100,-100,100]).tolist()))
