"""Local airframe mesh sections for airborne shadow proxies in metres."""
from lamp_stations import stations,edges,section,root,np,json
from functools import lru_cache

# Aircraft height in unreal SetFleetLights and extents used in optical calibration.
dims={'B739':(42.1,35.8,4.45),'A320neo':(37.57,35.8,4.15),'DA62':(9.2,14.6,1.22),
      'DA42':(8.56,13.55,1.18),'C172P':(8.2042,10.9728,1.64)}

@lru_cache(None)
def profile(key):
    a,b=edges(key)
    return a*[-1,1,1],b*[-1,1,1]

def detail(key):
    length,span,h=dims[key]
    jet=length>20
    print(key,'x forward. y right. z up')
    for y in np.array([.15,.25,.43,.58,.78,.92,.97])*.5*span:
        p=section(profile(key),1,y)
        p=p[p[:,0]>-length*.24]
        if not len(p):continue
        print('wing',np.round([y,p[:,0].max(),p[:,0].min(),p[:,2].mean(),p[:,2].min(),p[:,2].max()],2))
    p=section(profile(key),1,.034)
    tail=p[p[:,0]<-.235*length]
    print('fin',tail[tail[:,2].argmax()].round(2), 'tip',tail[tail[:,0].argmin()].round(2))
    for y in [.05*span,.11*span,.149*span]:
        q=section(profile(key),1,y)
        q=q[q[:,0]<-.24*length]
        if len(q):print('stabilizer',np.round([y,q[:,0].max(),q[:,0].min(),np.median(q[:,2])],2))
    for ratio in [-.36,-.24,.04,.30,.42,.48]:
        p=section(profile(key),0,length*ratio)
        q=p[(abs(p[:,1])<(.15 if jet else .07))&(p[:,2]>.22*h)]
        if len(q):print('body',np.round([length*ratio,q[:,2].min(),q[:,2].max()],2))
if __name__=='__main__':
    for key in dims:detail(key)
