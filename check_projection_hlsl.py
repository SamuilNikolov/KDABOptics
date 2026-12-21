"""Syntax and SM6 resource checks on all camera variants in a temporary directory.
This local DXC smoke test does not replace UE shader compilation or image QA.
"""
import subprocess,shutil,tempfile
from pathlib import Path
import stage_inset
import stage_solar
import stage_veil
import stage_integrate

def check():
    kit=Path('C:/Program Files (x86)/Windows Kits/10/bin')
    compiler=max(kit.glob('*/x64/dxc.exe'),key=lambda p:tuple(map(int,p.parents[1].name.split('.'))))
    folder=stage_inset.folder
    with tempfile.TemporaryDirectory() as temp:
        destination=Path(temp)
        for file in ['Fisheye.usf','RunwayAir.ush','AircraftLights.ush','InsetDetail.ush','PerspectiveWind.ush','MixedResolution.ush','SolarAirframe.ush']:
            if (folder/file).exists():shutil.copyfile(folder/file,destination/file)
        try:
            stage_inset.folder=destination
            stage_inset.stage()
            stage_inset.stage()
        finally:stage_inset.folder=folder
        try:
            stage_solar.folder=destination
            stage_solar.stage()
            stage_solar.stage()
        finally:stage_solar.folder=folder
        try:
            stage_veil.folder=destination
            stage_veil.stage()
            stage_veil.stage()
        finally:stage_veil.folder=folder
        try:
            stage_integrate.folder=destination
            stage_integrate.shader()
            stage_integrate.shader()
        finally:stage_integrate.folder=folder
        shader=destination/'Fisheye.usf'
        import stage_headroom
        code=shader.read_text()
        for name,anchor,addition in stage_headroom.edits:
            if name!=stage_headroom.shader or anchor+addition in code:continue
            assert code.count(anchor)==1
            code=code.replace(anchor,anchor+addition)
        shader.write_text(code)
        raw=shader.read_text().replace('#include "/Engine/Public/Platform.ush"','').replace('"/Project/','"')
        shader.write_text(raw)
        subprocess.run([str(compiler),'-T','cs_6_0','-E','FocusCS','-HV','2021',
            '-DOPTICS_DIRECT=0','-DOPTICS_ACCUMULATE=0','-Fo','focus.dxil',shader.name],
            cwd=temp,check=True)
        print('FocusCS compiled bytes',(destination/'focus.dxil').stat().st_size)
        for direct in (1,0):
            for acc in (0,1):
                result=subprocess.run([str(compiler),'-T','cs_6_0','-E','ProjectCS','-HV','2021',
                    '-DOPTICS_DIRECT='+str(direct),'-DOPTICS_ACCUMULATE='+str(acc),
                    '-Fo','check.dxil',shader.name],cwd=temp,capture_output=True,text=True)
                if result.stderr:print(result.stderr[:2000])
                result.check_returncode()
                print('direct',direct,'accumulate',acc,'compiled bytes',(destination/'check.dxil').stat().st_size)
if __name__=='__main__':check()
