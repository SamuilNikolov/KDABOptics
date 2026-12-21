"""Install the two local alternatives into new manifests, exclusively between sessions."""
from aisle_finish import base,out,src,read_json,save_json
import stage_integrate
from session_guard import claim
import shutil
import json
name='ParkConeMownWoodlineBoughShedCableRoofLab.json'

def variant(i):
    m=read_json(base/name)
    q,=[node for node in m['root']['children'] if node['content']['uri']==src.relative_to(base).as_posix()]
    q['content']['uri']=f'AisleStudy/aisle{i}.glb'
    return m

def edits(path):
    anchor='    const FString Path=Folder/Filename;'
    new='''    int32 Aisle=0;
    FParse::Value(FCommandLine::Get(),TEXT("OpticsAisle="),Aisle);
    if(Aisle==1 || Aisle==2) Filename=FString::Printf(TEXT("Aisle%d"),Aisle)+Filename;
    const FString Path=Folder/Filename;'''
    text=path.read_text()
    if new in text:return
    assert text.count(anchor)==1
    path.write_text(text.replace(anchor,new))

def stage(test=False):
    from pathlib import Path
    import tempfile
    cpp=stage_integrate.stage_fringe.src.parent/'ScenicSite.cpp'
    with tempfile.TemporaryDirectory() as work:
        sim=Path(work)/cpp.name
        shutil.copyfile(cpp,sim)
        edits(sim)
        edits(sim)
    proof=read_json(out/'proof.json')
    for i in (1,2):
        info=proof[i-1]
        assert info['same_geometry'] and info['modified']>190000
        data=variant(i)
        for q in data['root']['children']:
            p=q['content']['uri']
            f=out/Path(p).name if p.startswith('AisleStudy/') else base/p
            assert f.is_file(),f.name
        if not test:
            folder=base/'AisleStudy'
            folder.mkdir(exist_ok=True)
            target=folder/f'aisle{i}.glb'
            if not target.exists():shutil.copyfile(out/target.name,target)
            assert target.read_bytes()==(out/target.name).read_bytes()
            dest=base/f'Aisle{i}{name}'
            if not dest.exists():save_json(dest,data)
            assert read_json(dest)==data
    if not test:
        edits(cpp)
        stage_integrate.stage()

if __name__=='__main__':
    import sys
    if '--test' in sys.argv:stage(True)
    else:
        with claim():stage()
