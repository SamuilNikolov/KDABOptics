"""Stage a separate, local optical finish variant between UE sessions."""
from patina_finish import read_json,save_json,src,out,base
import stage_headroom,stage_aisle
from session_guard import claim
from pathlib import Path
import tempfile,shutil

name='Terminal'+stage_aisle.name
def variant():
    m=read_json(base/name)
    q,=[item for item in m['root']['children'] if item['content']['uri']==src.relative_to(base).as_posix()]
    q['content']['uri']='PatinaStudy/park.glb'
    return m

def edits(cpp):
    anchor='    const FString Path=Folder/Filename;'
    replacement='''    if(FParse::Param(FCommandLine::Get(),TEXT("OpticsPatina")))
        Filename=FString(TEXT("Patina"))+Filename;
'''+anchor
    text=cpp.read_text()
    if replacement in text:return
    assert text.count(anchor)==1
    cpp.write_text(text.replace(anchor,replacement))

def stage(test=False):
    cpp=stage_headroom.root/stage_headroom.app/'ScenicSite.cpp'
    with tempfile.TemporaryDirectory() as work:
        mock=Path(work)/cpp.name
        shutil.copyfile(cpp,mock)
        stage_aisle.edits(mock)
        edits(mock)
        edits(mock)
    proof=read_json(out/'proof.json')
    assert proof['unchanged_geometry'] and proof['unchanged_uvs'] and proof['modified']>100000
    data=variant()
    for node in data['root']['children']:
        uri=node['content']['uri']
        f=out/'park.glb' if uri.startswith('PatinaStudy/') else base/uri
        assert f.is_file(),f.name
    if test:return
    stage_headroom.stage()
    folder=base/'PatinaStudy'
    folder.mkdir(exist_ok=True)
    target=folder/'park.glb'
    if not target.exists():shutil.copyfile(out/target.name,target)
    assert target.read_bytes()==(out/target.name).read_bytes()
    dest=base/('Patina'+name)
    if not dest.exists():save_json(dest,data)
    assert read_json(dest)==data
    edits(cpp)
if __name__=='__main__':
    import sys
    if '--test' in sys.argv:stage(True)
    else:
        with claim():stage()
