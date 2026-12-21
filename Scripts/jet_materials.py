"""Create optional per-slot paint, keeping the imported and articulated assets intact."""
from pathlib import Path
import unreal as u
import hashlib,json,sys
root=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).parent
sys.path.insert(0,str(root/'Scripts'))
from optical_finishes import LIB,assets,load_trim
folder=root/'SourceAssets/Airline'
meta=(folder/'manifest.json').read_bytes()
info=json.loads(meta)
stamp=hashlib.sha256((root/'Scripts/jet_materials.py').read_bytes()+meta).hexdigest()[:18]
texture=load_trim(folder/info['file'],info)
dest='/Game/JetFinish'
ops={
'Fuselage':('Texture_6b2e988e9f',"""
if (abs(P.y)<199.) c=lerp(c,mark.rgb,mark.a);
"""),
'Fin':('Texture_89262cede3',"""
if (P.x>700. && P.z>485. && abs(P.y)<180.) c=lerp(navy,mark.rgb,mark.a);
if (abs(P.y)>1650. && P.z>300.) {
    c=lerp(navy,float3(.68,.005,.027),smoothstep(562.-aa,562.+aa,P.z+.18*(P.x-490.)));
}
"""),
'Nacelle':(None,"""
float front=P.x+(P.y>0.?555.:566.);
float z=P.z-178.;
float radius=length(float2(abs(P.y)-(P.y>0.?506.:495.),z));
float3 steel=float3(.23,.27,.33);
float3 inner=float3(.009,.014,.022);
float seam=min(abs(front-96.),min(abs(front-210.),abs(z-2.)));
c=navy*(1.-.65*saturate(.85/aa)*(1.-smoothstep(.3,.3+aa,seam)));
float lock=abs(frac((front-15.)/33.)-.5)*33.;
c=lerp(c,steel,(1.-smoothstep(1.,1.+aa,lock))*(1.-smoothstep(1.,1.+aa,abs(z+9.)))*saturate(2./aa));
float label=saturate((12.-abs(front-148.))/aa)*saturate((4.-abs(z-34.))/aa);
c=lerp(c,steel,label*saturate(2./aa));
if(radius<77. && front<125.) c=lerp(inner,steel,.09);
"""),
'Lip':(None,"""
float x=P.x+(P.y>0.?555.:566.);
float r=length(float2(abs(P.y)-(P.y>0.?506.:495.),P.z-179.));
c=lerp(float3(.45,.51,.57),float3(.047,.062,.078),smoothstep(8.-aa,8.+aa,x)*(1.-smoothstep(75.-aa,75.+aa,r)));
"""),
'Exhaust':(None,"""c=float3(.075,.084,.096);"""),
'Mount':(None,"""c=navy;"""),
'LeadingEdge':(None,"""c=float3(.31,.36,.4);""")}
physical={'Lip':(.29,.72),'Exhaust':(.44,.66),'LeadingEdge':(.31,.64)}
def build(name,source,code):
    path=dest+'/'+name
    if assets.does_asset_exist(path):
        mat=u.load_asset(path)
        assert isinstance(mat,u.Material)
        prev=assets.get_metadata_tag(mat,'KDABAirline')
        if prev==stamp:return mat
        assert prev,path
        LIB.delete_all_material_expressions(mat)
    else:
        mat=u.AssetToolsHelpers.get_asset_tools().create_asset(name,dest,u.Material,u.MaterialFactoryNew())
        assert mat,path
    mat.set_editor_property('two_sided',True)
    mat.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
    def node(cls,x,y):return LIB.create_material_expression(mat,cls,x,y)
    pos=node(u.MaterialExpressionWorldPosition,-1580,-700)
    local=node(u.MaterialExpressionTransformPosition,-1270,-700)
    local.set_editor_property('transform_source_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    local.set_editor_property('transform_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    assert LIB.connect_material_expressions(pos,'',local,'')
    if source:
        base=u.load_asset('/Game/Aircraft/LabB739/TEX_'+source)
        assert isinstance(base,u.Texture2D)
        under=node(u.MaterialExpressionTextureSample,-920,-150)
        under.set_editor_property('texture',base)
    else:
        under=node(u.MaterialExpressionConstant3Vector,-920,-150)
        under.set_editor_property('constant',u.LinearColor(.78,.805,.82,1.))
    decal=node(u.MaterialExpressionTextureObject,-930,-440)
    decal.set_editor_property('texture',texture)
    blend=node(u.MaterialExpressionCustom,-415,-280)
    blend.set_editor_property('description','Research fleet / 05')
    blend.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
    inputs=[]
    sources=[('P',local,''),('Under',under,'RGB' if source else ''),('Trim',decal,'')]
    for ident,_,_ in sources:
        pin=u.CustomInput()
        pin.set_editor_property('input_name',ident)
        inputs.append(pin)
    blend.set_editor_property('inputs',inputs)
    blend.set_editor_property('code',"""
float2 side=float2((P.x+2200.)/4400.,(1280.-P.z)/1240.);
float2 uv=clamp(side,.001,.999);
uv.y=uv.y*.5+(P.y<0. ? .5 : 0.);
float4 mark=Texture2DSample(Trim,TrimSampler,uv);
float3 navy=float3(.004,.014,.058);
float aa=clamp(length(fwidth(P))*.45,.25,6.);
float3 c=Under.rgb;
"""+code+"\nreturn c;")
    for ident,expression,channel in sources:
        assert LIB.connect_material_expressions(expression,channel,blend,ident)
    assert LIB.connect_material_property(blend,'',u.MaterialProperty.MP_BASE_COLOR)
    rough,metal=physical.get(name,(.31,0.))
    for i,(value,prop) in enumerate([(rough,u.MaterialProperty.MP_ROUGHNESS),(metal,u.MaterialProperty.MP_METALLIC),(.48,u.MaterialProperty.MP_SPECULAR)]):
        scalar=node(u.MaterialExpressionConstant,-375,170+i*110)
        scalar.set_editor_property('r',value)
        assert LIB.connect_material_property(scalar,'',prop)
    assets.set_metadata_tag(mat,'KDABAirline',stamp)
    LIB.recompile_material(mat)
    assert assets.save_loaded_asset(mat,False)
    return mat

report=dict(revision=stamp,artwork=info,surfaces={k:build(k,*v).get_path_name() for k,v in ops.items()})
def import_body():
    spec=json.loads((folder/'body.json').read_text())
    obj=folder/(spec['asset']+'.obj')
    assert hashlib.sha256(obj.read_bytes()).hexdigest()==spec['sha256']
    path=dest+'/'+spec['asset']
    mesh=u.load_asset(path) if assets.does_asset_exist(path) else None
    if mesh:
        assert isinstance(mesh,u.StaticMesh) and assets.get_metadata_tag(mesh,'KDABJetBody')
    if not mesh or assets.get_metadata_tag(mesh,'KDABJetBody')!=spec['sha256']:
        task=u.AssetImportTask()
        options=u.FbxImportUI()
        for field,value in [('import_mesh',True),('import_as_skeletal',False),('import_materials',False),('import_textures',False)]:
            options.set_editor_property(field,value)
        options.get_editor_property('static_mesh_import_data').set_editor_property('combine_meshes',True)
        for field,value in [('filename',str(obj)),('destination_path',dest),('automated',True),('replace_existing',True),('save',True),('options',options)]:
            task.set_editor_property(field,value)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        mesh=u.load_asset(path)
    assert isinstance(mesh,u.StaticMesh)
    lookup=dict(**report['surfaces'],Glass='/Game/OpticalFinishes/A320neo/Glass',
        Paint='/Game/OpticalFinishes/B739/Paint',Elevator='/Game/OpticalFinishes/B739/Texture_8201c4f0f2')
    names=[str(slot.get_editor_property('material_slot_name')) for slot in mesh.get_editor_property('static_materials')]
    assert set(names)==set(spec['materials'])==set(lookup),(names,spec['materials'])
    for i,name in enumerate(names):
        mat=u.load_asset(lookup[name])
        assert mat,lookup[name]
        if mesh.get_material(i)!=mat:mesh.set_material(i,mat)
    box=mesh.get_bounding_box()
    actual=[box.min.x,box.min.y,box.min.z,box.max.x,box.max.y,box.max.z]
    lo,hi=spec['lo'],spec['hi']
    error=max(abs(q-a) for q,a in zip(actual,[lo[0],-hi[1],lo[2],hi[0],-lo[1],hi[2]]))
    assert error<.04,(actual,error)
    assets.set_metadata_tag(mesh,'KDABJetBody',spec['sha256'])
    assert assets.save_loaded_asset(mesh,False)
    return dict(bounds_error_cm=error,source=spec['sha256'],slots=lookup)
report['body']=import_body()
(root/'Results/JetReview').mkdir(exist_ok=True)
(root/'Results/JetReview/import.json').write_text(json.dumps(report,indent=2))
print('JET_SURFACES',report)
