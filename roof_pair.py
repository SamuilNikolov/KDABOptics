"""Playback review of the earlier and revised rooftop recordings.
Two real-time takes per chapter. Apply one integer offset only to each recording.
No crop, spatial resampling, interpolation, tracking or changes to the exposure.
"""
from native_pairs import stamps,encode,inspect,read,write,export,ROOT,OUT,np
from cadence_reel import text
from roof_detail import plans
import subprocess,sys,tempfile,json
from pathlib import Path
N=330
W,H=2592,892

def align_shots(left,right):
    assert len(left)>525 and len(right)>525
    ref=left[195:195+N]
    start=min(range(len(right)-N+1),key=lambda j:np.mean(np.abs(ref-right[j:j+N])))
    err=1000*np.abs(ref-right[start:start+N])
    assert np.max(err)<180
    return [195,start],np.percentile(err,[50,95,100])

def settings(folder):
    trial=read(folder/'trial.json')
    film=read(folder/'film.json')
    assert film['size']==[1280,778] and trial['lenses']['cam0']['height']==720
    assert abs(trial['stats']['wall_speed']-1)<.02
    assert 'Google' in trial['maps'] and trial['progress']>=99.9
    return trial,stamps(folder)

def layout(caption,results,starts,count):
    layers=[]
    for j,((d,t),start) in enumerate(zip(results,starts)):
        label=['Earlier','Revised'][j]
        w=d['weather']
        params=f'{label}   /   Fog {w["fog_density"]:.5f}    ·    Sun {w["sun_elevation"]:.1f}°    ·    {d["stats"]["delivery_fps"]:.1f} fps'
        layers.append(f'[{j}:v]trim=start_frame={start}:end_frame={start+count},settb=1/30,setpts=N,'
            'pad=1296:892:8:106:color=0x08141e,'+text(params,20,62,27,'0xd3e1e5')+f'[p{j}]')
    layers.append('[p0][p1]hstack=inputs=2,'+text('KDAB    /    MicaPlex      •      '+caption,20,13,32,'0x93e4d2')+
        ','+text('Two simulations at 1×     /     Same lens and pose sequence     /     Native 1280 × 720',1434,17,26,'white')+'[v]')
    return ';'.join(layers)

def build(test):
    output=[]
    labels=[';FFMETADATA1','title=KDAB / MicaPlex / Earlier and revised rooftop views']
    count=6 if test else N
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work=Path(tmp)
        segments=[]
        for i,(actor,kind,title) in enumerate(plans):
            original=ROOT/f'A4_{kind}1'/f'{i:02d}_{actor}_{kind}'
            current=ROOT/f'M6_roof_{actor}'/f'00_{actor}_{kind}'
            if read(current.parent/'state.json',{}).get('stage')!='complete':continue
            caption=title+'   /   '+kind.capitalize()
            sources=[original,current]
            results=list(map(settings,sources))
            (d,t),(e,u)=results
            for k in ['fov','enu','forward','right','up','cx','cy','f_px']:
                assert np.allclose(d['lenses']['cam0'][k],e['lenses']['cam0'][k],rtol=0,atol=.0001)
            assert d['actor']==e['actor']==actor
            starts,ms=align_shots(t,u)
            dest=work/f'{actor}.mp4'
            graph=layout(caption,results,starts,count)
            encode([p/'Live.mp4' for p in sources],graph,dest)
            inspect(dest,count,[W,H])
            segments.append(f"file '{actor}.mp4'")
            start=len(output)*count
            labels+=['[CHAPTER]','TIMEBASE=1/30',f'START={start}',f'END={start+count}',f'title={caption}']
            output.append(dict(title=caption,start_s=start/30,frames=count,earlier_frame=starts[0],revised_frame=starts[1],
                earlier=original.relative_to(ROOT).as_posix(),revised=current.relative_to(ROOT).as_posix(),
                earlier_holds=int((np.diff(t[starts[0]:starts[0]+count])==0).sum()),
                revised_holds=int((np.diff(u[starts[1]:starts[1]+count])==0).sum()),
                p50_ms=round(float(ms[0]),3),p95_ms=round(float(ms[1]),3),max_ms=round(float(ms[2]),3)))
            print(actor,ms,flush=True)
            if test:break
        assert output
        spec=work/'files.list'
        chapters=work/'chapters.ffmeta'
        write(spec,'\n'.join(segments)+'\n')
        write(chapters,'\n'.join(labels)+'\n')
        movie=work/'RoofPair.mp4'
        subprocess.run(['ffmpeg','-loglevel','error','-nostdin','-f','concat','-safe','1','-i',str(spec),
            '-f','ffmetadata','-i',str(chapters),'-map','0:v','-map_metadata','1','-map_chapters','1',
            '-c','copy','-movflags','+faststart',str(movie)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        inspect(movie,len(output)*count,[W,H])
        meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-of','json',str(movie)]))
        for ch,r in zip(meta['chapters'],output,strict=True):
            assert abs(float(ch['start_time'])-r['start_s'])<.002 and ch['tags']['title']==r['title']
        if test:
            movie.replace(ROOT/'RoofProof.mp4')
        else:
            assert len(output)==5
            movie.replace(OUT/'RoofPair.mp4')
            export('RoofPair_chapters.csv',output)
if __name__=='__main__':build('--test' in sys.argv)
