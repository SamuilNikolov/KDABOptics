"""Declare the built-in UE procedural mesh module between serialized builds."""
from pathlib import Path
from session_guard import claim
import json,sys
def main():
    project=Path(__file__).parent/'Sim/KDABOptics.uproject'
    old=project.read_text('utf8')
    obj=json.loads(old)
    if any(p['Name']=='ProceduralMeshComponent' for p in obj['Plugins']):
        assert any(p['Name']=='ProceduralMeshComponent' and p['Enabled'] for p in obj['Plugins'])
        print('Mesh module already enabled')
        return
    marker='  {"Name":"SunPosition","Enabled":true}'
    assert old.count(marker)==1
    new=old.replace(marker,marker+',\n  {"Name":"ProceduralMeshComponent","Enabled":true}')
    obj['Plugins'].append(dict(Name='ProceduralMeshComponent',Enabled=True))
    assert json.loads(new)==obj
    if '--apply' in sys.argv:
        with claim():
            if project.read_text('utf8')!=old:raise RuntimeError('Project changed')
            temp=project.with_suffix('.pending')
            temp.write_text(new,encoding='utf8',newline='\n')
            temp.replace(project)
        print('Enabled built-in mesh module')
    else:print('Verified module declaration. No live changes.')
if __name__=='__main__':main()
