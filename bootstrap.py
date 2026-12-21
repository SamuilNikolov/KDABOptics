"""Stage only the locally available research assets. Never copy ion settings or editor state."""
from pathlib import Path
import shutil
import os
root=Path(__file__).resolve().parent
src=root.parent/'KDAB_ADSB_DigitalTwin'
def copy(path):
    a,b=src/path,root/path
    if b.exists(): return
    b.parent.mkdir(parents=True,exist_ok=True)
    if a.is_dir():
        shutil.copytree(a,b,ignore=shutil.ignore_patterns('C172P_UVTest','.vs','*.pdb','*.ipch'))
    else: shutil.copy2(a,b)
for path in ['Data/USGS/provenance.json','Data/USGS/KDAB_3DEP_513.tif','Data/USGS/KDAB_USGS_Ortho_4096.png',
             'SourceAssets/Prepared/aircraft_manifest.json','SourceAssets/Prepared/MicaPlex_Camera.json',
             'SourceAssets/FlightGear/source_manifest.json','Data/DA52_provenance.json']:
    copy(path)
legacy=Path(os.environ.get('KDAB_LEGACY',root.parents[2]/'Unreal Projects'/'ADSB_Spoof'))
if not (root/'Sim/Content/Aircraft').exists():
    shutil.copytree(legacy/'Content/Aircraft',root/'Sim/Content/Aircraft')
if not (root/'SourceAssets/Fleet').exists():
    shutil.copytree(legacy/'SourceAssets',root/'SourceAssets/Fleet',ignore=shutil.ignore_patterns('B737_800'))
for folder in ['Sim/Content/Maps','Sim/Saved','Scripts','Results']:
    (root/folder).mkdir(parents=True,exist_ok=True)
print('Staged',len(list((root/'Sim').rglob('*.uasset'))),'assets')
