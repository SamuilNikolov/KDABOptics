"""Import independent moving sections and generate project-specific materials. No map changes."""
import unreal as u,json,traceback
from pathlib import Path
root=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).parent
plan=json.loads((root/'Data/articulation.json').read_text())
surfaces=json.loads((root/'Results/assembly.json').read_text())['surfaces']
folder='/Game/Moving'
assets=u.EditorAssetLibrary
report={'parts':{}}
last=root/'Results/part_import.json'
prior=json.loads(last.read_text())['parts'] if last.exists() else {}
def val(x):return [x.x,x.y,x.z]
def import_part(key,item):
    name=item['asset']
    obj=root/'SourceAssets/Articulated'/key/(name+'.obj')
    path=folder+'/'+name
    if not assets.does_asset_exist(path) or prior.get(name,{}).get('source')!=item['sha256']:
        task=u.AssetImportTask()
        options=u.FbxImportUI()
        for field,value in [('import_mesh',True),('import_as_skeletal',False),('import_materials',False),('import_textures',False)]:
            options.set_editor_property(field,value)
        options.get_editor_property('static_mesh_import_data').set_editor_property('combine_meshes',True)
        for field,value in [('filename',str(obj)),('destination_path',folder),('automated',True),('replace_existing',True),('save',True),('options',options)]:
            task.set_editor_property(field,value)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    mesh=u.load_asset(path)
    assert isinstance(mesh,u.StaticMesh),path
    bounds=mesh.get_bounding_box()
    lo,hi=val(bounds.min),val(bounds.max)
    target=[item['lo'][0],-item['hi'][1],item['lo'][2],item['hi'][0],-item['lo'][1],item['hi'][2]]
    slots=mesh.get_editor_property('static_materials')
    names=[str(slot.get_editor_property('material_slot_name')) for slot in slots]
    record=dict(lo=lo,hi=hi,expected=target,slots=names,assigned=[],source=item['sha256'])
    report['parts'][name]=record
    record['bounds_error_cm']=max(abs(a-b) for a,b in zip(lo+hi,target))
    assert record['bounds_error_cm']<.04,(name,record)
    assert set(names)==set(item['materials']),(name,names,item['materials'])
    lookup={q['name']:q['path'] for q in surfaces[key]}
    if key=='B739':lookup.update({q['name']:q['path'] for q in surfaces['DA62'] if q['name'] in ('Hub','Tire')})
    for i,slot in enumerate(names):
        material=u.load_asset(lookup['M_DiamondBody' if slot=='Demonstrator' else slot])
        assert material,(name,slot)
        if mesh.get_material(i)!=material:mesh.set_material(i,material)
        record['assigned'].append(material.get_name())
    assert assets.save_loaded_asset(mesh,False),name
try:
    import sys
    sys.path.insert(0,str(root/'Scripts'))
    from optical_finishes import prepare
    report['finishes']=prepare(surfaces,root)
    for key,model in plan.items():
        for item in model['parts'].values():import_part(key,item)
    report['success']=True
except Exception:
    report['error']=traceback.format_exc()
    raise
finally:
    (root/'Results/part_import.json').write_text(json.dumps(report,indent=2))
