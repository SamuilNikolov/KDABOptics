"""Read-only checks for the existing Windows KDAB Optics lab. No editor or network."""
from pathlib import Path
import json,sys,platform,hashlib,importlib,struct,shutil
from urllib.parse import urlsplit

root=Path(__file__).resolve().parent
sim=root/'Sim'
content=sim/'Content'
engine=Path('C:/Program Files/Epic Games/UE_5.6/Engine')
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def require(ok,label):
    if not ok:raise ValueError(label)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def installation():
    project=load(sim/'KDABOptics.uproject')
    require(project['EngineAssociation']=='5.6','Unreal version mismatch')
    version=load(engine/'Build/Build.version')
    build=load(engine/'Binaries/Win64/UnrealEditor.modules')['BuildId']
    require((engine/'Binaries/Win64/UnrealEditor-Cmd.exe').is_file(),'Missing command-line engine')
    require((content/'Maps/Observatory.umap').stat().st_size>1024,'No observatory map')
    config=(sim/'Config/DefaultEngine.ini').read_text()
    require('GameDefaultMap=/Game/Maps/Observatory' in config,'Game startup map changed')
    plugin=next((engine/'Plugins/Marketplace').glob('Cesium*/CesiumForUnreal.uplugin'),None)
    require(plugin,'Cesium for Unreal missing in UE 5.6')
    modules=load(sim/'Binaries/Win64/UnrealEditor.modules')
    require(modules['BuildId']==build,'Module and engine build IDs differ')
    for name in ['KDABOptics','OpticsImaging']:
        lib=sim/'Binaries/Win64'/modules['Modules'][name]
        require(lib.stat().st_size>1024,'Missing module '+name)
        inputs=[q for q in (sim/'Source'/name).rglob('*') if q.is_file()]
        require(max(q.stat().st_mtime for q in inputs)<=lib.stat().st_mtime+1,
                'Sources newer than '+name+' module. Compile with .\\build.ps1')
    return 'Unreal '+'.'.join(str(version[k]) for k in ('MajorVersion','MinorVersion','PatchVersion'))+' and Cesium '+load(plugin)['VersionName']
def environment():
    require(platform.system()=='Windows' and struct.calcsize('P')==8,'Use 64-bit Windows Python')
    sys.path.insert(0,str(root/'.deps'))
    results=[platform.python_version()]
    for pkg in ('numpy','scipy','cv2','pyproj','PIL'):
        results.append(pkg+' '+importlib.import_module(pkg).__version__)
    from proposals import Classifier
    import numpy as np
    y=np.asarray(Classifier()(np.zeros((1,3,24,24),'f')))
    require(y.size==1 and np.isfinite(y).all(),'Proposal classifier failed')
    return ', '.join(results)
def sensors():
    from optics import Lens
    import numpy as np
    rig=load(root/'Data/rig.json')
    require([q['id'] for q in rig['cameras']]==['cam'+str(k) for k in range(6)],'Expected six camera IDs')
    for cam in rig['cameras']:
        l=Lens(rig,cam)
        p=l.center+np.array([[0,0],[20,-20],[0,l.radius*.9]])
        rays,ok=l.rays(p)
        px,inside=l.project(l.eye+100*rays)
        require(ok.all() and inside.all() and abs(p-px).max()<.001,'Invalid lens '+cam['id'])
    return 'Six calibrated optical axes and inverse projections'
def aircraft():
    import numpy as np
    rows=load(root/'Data/scene.json')['aircraft']
    schedule=load(root/'Data/circuits.json')
    models=load(root/'Data/articulation.json')
    expected={'C172P','DA42','DA62','A320neo','B739'}
    require(expected==set(models)==set(schedule['tracks'])=={a['id'] for a in rows},'Inconsistent fleet IDs')
    total=0
    for k in expected:
        track=np.fromfile(root/f'Data/Circuits/{k}.bin',dtype='<f8').reshape(-1,6)
        n=schedule['tracks'][k]['period']*schedule['hz']
        require(len(track)==n and np.isfinite(track).all(),'Invalid replay '+k)
        for v in models[k]['parts'].values():
            asset=content/'Moving'/(v['asset']+'.uasset')
            require(asset.stat().st_size>128,'Missing moving component '+v['asset'])
            total+=1
    require((content/'JetFinish/B739Lab.uasset').is_file(),'Missing alternate paint')
    return f'Five aircraft, {total} articulated sections, {schedule["hz"]} Hz position source'
def site():
    directory=content/'KDABTiles'
    report=load(root/'Results/Scenery/Validation.json')
    for filename,expected in [('tileset.json',41),('Scenic.json',44)]:
        data=load(directory/filename)
        nodes=data['root']['children']
        require(len(nodes)==expected,'Tile count changed')
        for node in nodes:
            uri=node['content']['uri']
            p=(directory/uri).resolve()
            require(not urlsplit(uri).scheme and p.is_relative_to(directory.resolve()),'Nonlocal tile reference')
            with p.open('rb') as f:
                signature,version,size=struct.unpack('<4sII',f.read(12))
            require(signature==b'glTF' and version==2 and size==p.stat().st_size,'Invalid GLB '+uri)
            if uri.startswith('Scenic/'):
                require(digest(p)==report['assets'][p.stem]['sha256'],'Altered scenery '+uri)
    require(digest(directory/'tileset.json')==report['baseline'],'Base tileset changed')
    layout=directory/'Scenic/parking.json'
    require(digest(layout)==report['parking'] and len(load(layout)['aircraft'])==42,'Invalid parking plan')
    return '41 base tiles, 44 enhanced tiles, 42 parked aircraft'
def main():
    failed=[]
    for title,check in [('Runtime',installation),('Python',environment),('Sensors',sensors),('Fleet',aircraft),('Site',site)]:
        try:print('[ok]',title,'-',check())
        except Exception as e:
            failed.append(title)
            print('[failed]',title,'-',e)
    print('Disk free',round(shutil.disk_usage(root).free/1e9,1),'GB')
    return int(bool(failed))
if __name__=='__main__':sys.exit(main())
