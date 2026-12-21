"""Create dedicated masked leaf materials without modifying the level or base foliage."""
from pathlib import Path
import unreal as u
import json
root=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).parent
lib=u.MaterialEditingLibrary
path='/Game/CrownLab'
def node(cls,x,y,**kw):
    e=lib.create_material_expression(mat,cls,x,y)
    for k,v in kw.items():e.set_editor_property(k,v)
    return e
def to(src,pin,prop):
    assert lib.connect_material_property(src,pin,getattr(u.MaterialProperty,'MP_'+prop))
def connect(src,pin,dest,slot):
    assert lib.connect_material_expressions(src,pin,dest,slot)
def tint(src,rgb,y):
    value=node(u.MaterialExpressionConstant3Vector,-710,y,constant=u.LinearColor(*rgb,1))
    mult=node(u.MaterialExpressionMultiply,-455,y)
    connect(src,'RGB',mult,'A')
    connect(value,'',mult,'B')
    return mult
report={}
for name,mode,base,trans in [
   ('M_LeafScatter','scatter',(.80,.74,.91),(.51,.48,.33)),
   ('M_LeafCluster','volume',(.78,.68,.86),(.44,.42,.31)),
   ('M_LeafSoft','volume',(.72,.65,.81),(.78,.69,.57))]:
    full=path+'/'+name
    if u.EditorAssetLibrary.does_asset_exist(full):
        report[name]='exists'
        continue
    mat=u.AssetToolsHelpers.get_asset_tools().create_asset(name,path,u.Material,u.MaterialFactoryNew())
    assert mat
    shade=next(getattr(u.MaterialShadingModel,m) for m in dir(u.MaterialShadingModel) if m.startswith('MSM_') and 'FOLIAGE' in m)
    for k,v in dict(blend_mode=u.BlendMode.BLEND_MASKED,two_sided=True,opacity_mask_clip_value=.41,shading_model=shade).items():
        mat.set_editor_property(k,v)
    tex=node(u.MaterialExpressionTextureSampleParameter2D,-1030,-180,parameter_name='baseColorTexture',
             texture=u.load_asset('/Engine/EngineResources/WhiteSquareTexture'))
    to(tint(tex,base,-360),'','BASE_COLOR')
    to(tint(tex,trans,120),'','SUBSURFACE_COLOR')
    to(tex,'A','OPACITY_MASK')
    for j,(target,r) in enumerate([('ROUGHNESS',.86),('SPECULAR',.135)]):
        to(node(u.MaterialExpressionConstant,-410,300+100*j,r=r),'',target)
    if mode=='volume':
        # Normals follow a whole spray of leaves, including its reverse-facing triangles.
        side=node(u.MaterialExpressionTwoSidedSign,-710,640)
        normal=node(u.MaterialExpressionConstant3Vector,-710,780,constant=u.LinearColor(0,0,1,1))
        t=node(u.MaterialExpressionMultiply,-410,680)
        connect(normal,'',t,'A')
        connect(side,'',t,'B')
        to(t,'','NORMAL')
    lib.recompile_material(mat)
    assert u.EditorAssetLibrary.save_loaded_asset(mat)
    report[name]=str(shade)
dest=root/'Results/Overnight/LeafMaterials.json'
dest.write_text(json.dumps(report,indent=2),'utf8')
