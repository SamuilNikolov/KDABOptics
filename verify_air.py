"""Compile the candidate lens passes with the Windows SDK, outside active UE files."""
from stage_lamps import root,inject,hook,source
from pathlib import Path
import subprocess,tempfile,os
def check():
    versions=list((Path(os.environ["ProgramFiles(x86)"])/'Windows Kits/10/bin').glob('*/x64/dxc.exe'))
    dxc=max(versions,key=lambda p:tuple(int(x) for x in p.parent.parent.name.split('.')))
    src=inject((root/'Sim/Shaders/Fisheye.usf').read_text('utf8')).replace(hook,source())
    air='\n'.join((root/'ShaderLab'/k).read_text('utf8') for k in ('RunwayAir.ush','SpanHeight.ush','CableCoverage.ush','Parallax.ush'))
    src=src.replace('#include "/Engine/Public/Platform.ush"','').replace('#include "/Project/RunwayAir.ush"',air)
    with tempfile.TemporaryDirectory(dir=root/'ShaderLab') as d:
        path=Path(d)/'lens.hlsl'
        path.write_text(src,encoding='utf8')
        for entry,detail,accum in [('ProjectCS',0,0),('ProjectCS',1,0),('ProjectCS',0,1),('ProjectCS',1,1),('FocusCS',0,0)]:
            result=path.with_suffix('.dxil')
            cmd=[dxc,'-T','cs_6_0','-E',entry,'-D',f'OPTICS_DIRECT={detail}','-D',f'OPTICS_ACCUMULATE={accum}','-Fo',result,path]
            p=subprocess.run(cmd,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            if p.stderr:print(p.stderr.decode('utf8','replace')[:1200].encode('ascii','replace').decode())
            if p.returncode:raise SystemExit(p.returncode)
            print(entry,detail,accum,result.stat().st_size)
if __name__=='__main__':check()
