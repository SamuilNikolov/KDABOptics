"""Two A320neo phases in matched, native-scale pairs. Retain complete credits."""
from native_pairs import ROOT,OUT,stamps,align,read,export,encode,inspect,np
from cadence_reel import text

def build():
    n=480
    rows=[]
    paths=[]
    graph=[]
    for k,kind in enumerate(['landing','departure']):
        sources=[ROOT/f'F5_fan{i}_{kind}'/f'00_A320neo_{kind}' for i in range(2)]
        t=[read(p/'trial.json') for p in sources]
        assert t[0]['dark_fan_sections']==0 and t[1]['dark_fan_sections']>=2
        for key in ['enu','forward','up','ev','fov','sigma_center_px','electrons']:
            assert np.allclose(t[0]['lenses']['cam0'][key],t[1]['lenses']['cam0'][key])
        for key in ['sun_elevation','sun_azimuth','fog_density','sky_factor']:
            assert np.isclose(t[0]['weather'][key],t[1]['weather'][key])
        # Preserve the large airframe at the end of each flight window.
        a,b=[stamps(p) for p in sources]
        u,v,ms=align(-a[::-1],-b[::-1],n)
        left=len(a)-n-u
        right=len(b)-n-v
        assert ms[1]<100 and ms[2]<200
        rows.append(dict(phase=kind,first_left=left,first_right=right,frames=n,
            median_offset_ms=ms[0],p95_offset_ms=ms[1],max_offset_ms=ms[2]))
        for i,(p,start,finish) in enumerate(zip(sources,[left,right],['Original','Matte blades'])):
            f=read(p/'film.json')
            assert f['size']==[1280,778] and f['camera_indices']==[0]
            j=k*2+i
            title=f'A320neo    /    {kind.title()}    /    {finish}'
            graph.append(f'[{j}:v]trim=start_frame={start}:end_frame={start+n},settb=1/30,setpts=N,'
                'pad=1296:840:x=8:y=52:color=0x0a141b,'+text(title,20,12,27,'0x91e0d2')+f'[v{j}]')
            paths.append(p/'Live.mp4')
    graph.extend(['[v0][v1]hstack=inputs=2[a]','[v2][v3]hstack=inputs=2[b]','[a][b]vstack=inputs=2[v]'])
    dest=ROOT/'FanPair.tmp.mp4'
    encode(paths,';'.join(graph),dest)
    print(inspect(dest,n,[2592,1680]),rows)
    dest.replace(OUT/'FanPair.mp4')
    export('fan_alignment.csv',rows)
if __name__=='__main__':build()
