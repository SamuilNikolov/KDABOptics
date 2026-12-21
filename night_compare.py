"""Synchronize completed passes by simulation time and retain both full credited video frames."""
from night_report import ROOT,OUT,inspect,read,write
import subprocess,json,numpy as np,sys
def compare(tag,output,reference='A_paint_before',titles=None):
    old=ROOT/reference;new=ROOT/tag
    if titles is None:
        if reference!='A_paint_before':raise ValueError('Titles required for new comparison')
        titles=('EARLIER   /   ORIGINAL CANOPY','UPDATED   /   BRANCHES AND LEAF LIGHTING    +    RUNWAY DETAIL    +    PROJECTED SHADOWS')
    assert read(old/'state.json')['stage']=='complete'
    assert read(new/'state.json')['stage']=='complete'
    parts=[];manifest=[];n=0
    for k,d in enumerate(sorted(new.glob('*/Live.mp4'))):
        before,=old.glob('*'+d.parent.name[2:]+'/Live.mp4')
        inputs=[before,d]
        times=[];sizes=[]
        for p in inputs:
            m=read(p.parent/'film.json')
            sizes.append(m['size'])
            assert m['output_fps']==30
            t=np.loadtxt(p.parent/'timestamps.csv',delimiter=',',skiprows=1)
            index=dict(zip(t[:,4].astype(int),t[:,3]))
            times.append(np.array([index[x] for x in m['serials']]))
        assert sizes[0]==sizes[1]==[1936,746]
        start=max(v[0] for v in times)
        j=[int(np.argmin(abs(s-start))) for s in times]
        count=min(len(s)-q for s,q in zip(times,j))
        dt=abs(times[0][j[0]:j[0]+count]-times[1][j[1]:j[1]+count])
        manifest.append(dict(before=before.relative_to(ROOT).as_posix(),after=d.relative_to(ROOT).as_posix(),
            start_frames=j,count=count,median_ms=float(np.median(dt)*1e3),p95_ms=float(np.percentile(dt,95)*1e3),max_ms=float(dt.max()*1e3)))
        dest=OUT/f'{output}_{k}.mp4'
        def band(i,label):
            return (f'[{i}:v]trim=start_frame={j[i]}:end_frame={j[i]+count},setpts=PTS-STARTPTS,'
                f"pad=iw:ih+40:0:40:0x102532,drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':"
                f"text='{label}':fontcolor=white:fontsize=21:x=16:y=5[v{i}]")
        layers=band(0,titles[0])+';'+band(1,titles[1])+';[v0][v1]vstack=inputs=2[v]'
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-y','-threads','2','-i',str(before),'-threads','2','-i',str(d),
         '-filter_complex_threads','2','-filter_complex',layers,'-map','[v]','-an','-vcodec','libx264','-r','30','-bf','0','-pix_fmt','yuv420p','-crf','15','-threads','2','-preset','veryfast',str(dest)],check=True)
        parts.append("file '"+dest.name+"'\n")
        n+=count
    write(OUT/(output+'.txt'),''.join(parts))
    target=OUT/(output+'.mp4')
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(OUT/(output+'.txt')),'-c','copy','-movflags','+faststart',str(target)],check=True)
    inspect(target,n,[1936,1572])
    write(OUT/(output+'.json'),json.dumps(manifest,indent=2))
    print(n,'frames, p95 simulation deltas in ms', [round(s['p95_ms'],2) for s in manifest])
if __name__=='__main__':compare(*sys.argv[1:])
