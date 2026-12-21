"""Compare six-sensor delivery and native footprints in three distinct flight runs.
The first camera in each array is recorded. Only trim the clip starts and ends.
"""
import numpy as np, tempfile,sys
from pathlib import Path
from native_pairs import ROOT,OUT,read,export,stamps,encode,inspect
from native_pace import analyze
from native_bounds import measure,Fleet,envelope

COUNT=348
COL=1056
H=1344

def sources(test):
    views=[]
    previous=None
    for e in [768,896,1024]:
        picks=[p for p in sorted(ROOT.glob(f'N5_pace{e}_*')) if read(p/'state.json',{}).get('stage')=='complete']
        if not test:assert len(picks)==3
        choices=sorted((analyze(p)[0]['fps'],p) for p in picks)
        fps,p=choices[len(picks)//2]
        folder=p/'00_B739_ring'
        d=read(folder/'trial.json')
        m=read(folder/'film.json')
        assert m['size'][0]==e and m['size'][1]<=1100
        assert abs(d['stats']['wall_speed']-1)<.01 and d['progress']>=99.9 and 'Google' in d['maps']
        c=d['lenses']['cam0']
        if previous:
            for k in ['enu','forward','up','right','ev','falloff_ev','fov']:
                assert np.allclose(c[k],previous[k],atol=1e-5,rtol=0)
        previous=c
        views.append((folder,stamps(folder),np.asarray(m['serials']),e,fps))
    return views

def offsets(views):
    # Use a single shift for each clip, preserving all timing irregularities.
    reference=views[0][1][20:20+COUNT]
    starts=[]
    for _,t,*rest in views:
        shift=min(range(len(t)-COUNT+1),key=lambda j:np.mean(np.abs(reference-t[j:j+COUNT])))
        starts.append(shift)
    times=np.stack([v[1][j:j+COUNT] for j,v in zip(starts,views)])
    span=np.ptp(times,axis=0)*1000
    assert max(span)<160
    return starts,span

def text(s,x,y,size,color='white'):
    assert not set(s)&set("':[]%,;")
    return ("drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':"
            f"text='{s}':x={x}:y={y}:fontsize={size}:fontcolor={color}")

def build(test=False):
    views=sources(test)
    starts,spread=offsets(views)
    fleet=Fleet()
    hull=envelope('B739')
    rows=[]
    paths=[]
    graph=[]
    n=4 if test else COUNT
    mint='0x91e0d2'
    pale='0xc3d4dd'
    chart=np.zeros((16,3*COL,3),np.uint8)
    chart[:]=[10,20,27]
    for i,(j,(folder,t,serial,e,fps)) in enumerate(zip(starts,views)):
        window=slice(j,j+COUNT)
        area=measure(fleet,hull,folder,t[window])
        assert area['fully_inside']==COUNT,area
        held=np.r_[False,np.diff(serial[window])==0]
        left=COL*i+(COL-2*COUNT)//2
        strip=chart[:,left:left+COUNT*2]
        strip[:]=[33,93,99]
        strip[:,np.repeat(held,2)]=[250,145,87]
        paths.append(folder/'Live.mp4')
        label=f'{e} × {e}    /    {fps:.1f} updates per second'
        subtitle=f"{area['width_median_px']:.1f} px median projected width    ·    {held.sum()} repeated frames"
        print(folder.parent.name,label,subtitle,area['fully_inside'])
        rows.append(dict(**area,source_start=j,updates_s=round(fps,3),held=int(held.sum()),
                         across_runs_p95_ms=round(float(np.percentile(spread,95)),3),
                         across_runs_max_ms=round(float(np.max(spread)),3)))
        graph.append(f'[{i}:v]trim=start_frame={j}:end_frame={j+n},settb=1/30,setpts=N,'
            f'pad={COL}:{H}:x=(ow-iw)/2:y=202+trunc((1100-ih)/4)*2:color=0x0a141b,'
            +text(label,'(w-text_w)/2',76,33)+','+text(subtitle,'(w-text_w)/2',124,24,pale)+f'[v{i}]')
    graph.append('[v0][v1][v2]hstack=inputs=3[panel]')
    graph.append('[panel][3:v]overlay=x=0:y=170:eof_action=repeat,'
        +text('KDAB     /     MicaPlex     •     Simulated 737-900ER     /     190° equisolid     /     Native pixels',24,15,30,mint)+','
        +text('Six cameras active     /     One recorded     /     Separate runs aligned in time',1820,17,27,pale)+','
        +text('Orange bars mark repeated frames in 30 fps playback.   The white marker follows the recorded timeline.',24,1306,23,'0xffbb87')+','
        +','.join(text('|',f'{i*COL+(COL-COUNT*2)//2-4}+2*n',162,30) for i in range(3))+'[v]')
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        chartfile=Path(tmp)/'holds.ppm'
        chartfile.write_bytes(f'P6\n{chart.shape[1]} {chart.shape[0]}\n255\n'.encode()+chart.tobytes())
        movie=Path(tmp)/'Cadence.mp4'
        encode(paths+[chartfile],';'.join(graph),movie)
        result=inspect(movie,n,[3*COL,H])
        print(result)
        if not test:
            movie.replace(OUT/'Cadence.mp4')
            export('cadence.csv',rows)
        else:
            import shutil
            shutil.copyfile(movie,ROOT/'CadenceProof.mp4')
if __name__=='__main__':build('--test' in sys.argv)
