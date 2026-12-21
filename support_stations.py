"""Derive thin supports from local district lidar only. Heads remain part of
the streamed city. No inference from tile data. ENU metres.
"""
import numpy as np
from scipy.spatial import cKDTree
from night_report import ROOT,read,export
from optics import lens_from_record
from pathlib import Path
folder=Path(__file__).resolve().parent
def fit():
    d=np.load(folder/'Data/Lidar/district.npy',mmap_mode='r')
    window=d[(d[:,0]>-1645)&(d[:,0]<-917)&(d[:,1]>-175)&(d[:,1]<162),:3].astype(float)
    tops=window[(window[:,2]>20.)&(window[:,2]<28.2)]
    tree=cKDTree(window[:,:2])
    sites=[]
    while tops.size:
        candidate=tops[np.argmax(tops[:,2])]
        close=np.linalg.norm(tops[:,:2]-candidate[:2],axis=1)<7.5
        group=tops[close];tops=tops[~close]
        if len(group)<6:continue
        head=np.percentile(group[:,2],75)
        rack=group[abs(group[:,2]-head)<1.24]
        if len(rack)<5 or np.linalg.norm(np.ptp(rack[:,:2],axis=0))<2.1:continue
        seed=(rack[:,:2].min(0)+rack[:,:2].max(0))/2
        local=window[tree.query_ball_point(seed,2.0)]
        stem=local[(local[:,2]>10)&(local[:,2]<head-3)]
        if len(stem)<2:continue
        center=np.median(stem[:,:2],axis=0)
        stem=stem[np.linalg.norm(stem[:,:2]-center,axis=1)<.65]
        if len(stem)<2 or np.ptp(stem[:,2])<1.1:continue
        x,y=np.median(stem[:,:2],axis=0)
        e=np.linalg.norm(stem[:,:2]-[x,y],axis=1)
        sites.append((x,y,head,len(stem),round(float(e.max()),3),len(rack)))
    return sorted(sites,key=lambda a:a[1])
def write():
    stations=fit()
    assert 16<=len(stations)<=50
    meta=read(ROOT/'V_wood1/00_B739_rotate/trial.json')
    c=lens_from_record(dict(edge=meta['edge'],cameras=meta['lenses']),1,True)
    rows=[]
    hlsl=['// USGS 2018 district survey. ENU metres.',
           'static const float3 SupportSites['+str(len(stations))+']={']
    for i,(x,y,z,n,err,head) in enumerate(stations):
        pixel,valid=c.project([x,y,z])
        rows.append(dict(id=i,east=round(x,3),north=round(y,3),top_m=round(z,3),stem_returns=n,
                         head_returns=head,stem_max_r_m=err,px=round(float(pixel[0]),2),py=round(float(pixel[1]),2),in_view=int(valid)))
        hlsl.append('    float3(%.3f,%.3f,%.3f)'%(x,y,z)+(',' if i+1<len(stations) else ''))
    hlsl+=['};','static const uint SupportCount='+str(len(stations))+'u;']
    (folder/'ShaderLab/SupportSites.ush').write_text('\n'.join(hlsl)+'\n',encoding='utf8')
    export('supports.csv',rows)
    print(len(rows),'masts',sum(r['in_view'] for r in rows),'in frame')
    print('centres',[round(r['px']) for r in rows])
if __name__=='__main__':write()
