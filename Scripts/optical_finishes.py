"""Project-owned surfaces for articulated meshes only. Original imports remain intact."""
import unreal as u
from pathlib import Path
import hashlib,json

LIB=u.MaterialEditingLibrary
assets=u.EditorAssetLibrary
root='/Game/OpticalFinishes'
def profile(key,name):
    # Linear reflectance, roughness, metallic fraction, specular.
    solid={
        'Paint':((.78,.805,.82),.30,0,.48),
        'Blue':((.012,.047,.135),.285,0,.47),
        'Red':((.65,.016,.009),.28,0,.48),
        'Prop':((.013,.018,.023),.47,.05,.32),
        'Gold':((.92,.51,.055),.31,.12,.49),
        'Glass':((.005,.016,.028),.135,0,.53),
        'Tire':((.011,.013,.016),.81,0,.22),
        'Hub':((.53,.58,.62),.38,.62,.46),
        'Metal':((.52,.57,.60),.29,.77,.5)}
    if name in solid:return solid[name]
    if name in ('Texture_b17d1ffc60','Texture_92ab5aad99'):return None,.40,.28,.42
    if name in ('Texture_c00e312561','Texture_03d43803e7'):return None,.56,.15,.4
    if name.startswith('Texture_') or name=='M_DiamondBody':
        return None,.31 if key in ('B739','A320neo') else .285,0.,.48
    raise ValueError(name)

trim_slots={'C172P':('Texture_e1a2a859b2','Paint'),'DA42':('Texture_22a52d1203',),'DA62':('M_DiamondBody',)}
def load_trim(source,info):
    dest=root+'/Trim'
    path=dest+'/'+source.stem
    assert hashlib.sha256(source.read_bytes()).hexdigest()==info['sha256']
    if assets.does_asset_exist(path):
        original=u.load_asset(path)
        assert isinstance(original,u.Texture2D)
        old=assets.get_metadata_tag(original,'KDABPaint')
        if old==info['sha256']:return original
        assert old,path
    task=u.AssetImportTask()
    for field,value in [('filename',str(source)),('destination_path',dest),('automated',True),('replace_existing',True),('save',True)]:
        task.set_editor_property(field,value)
    u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    texture=u.load_asset(path)
    assert isinstance(texture,u.Texture2D),path
    texture.set_editor_property('never_stream',True)
    texture.set_editor_property('srgb',True)
    assets.set_metadata_tag(texture,'KDABPaint',info['sha256'])
    assert assets.save_loaded_asset(texture,False)
    return texture

def nacelle(node,under):
    # Model-space centimetres. Only affect the white forward shells of the DA62.
    pos=node(u.MaterialExpressionWorldPosition,-1480,-660)
    local=node(u.MaterialExpressionTransformPosition,-1180,-660)
    local.set_editor_property('transform_source_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    local.set_editor_property('transform_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    assert LIB.connect_material_expressions(pos,'',local,'')
    mat=node(u.MaterialExpressionCustom,-480,-220)
    mat.set_editor_property('description','Illustrative cowling details')
    mat.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
    pins=[]
    for ident in ('P','Coat'):
        pin=u.CustomInput()
        pin.set_editor_property('input_name',ident)
        pins.append(pin)
    mat.set_editor_property('inputs',pins)
    mat.set_editor_property('code',"""
float3 c=Coat;
float x=P.x, y=abs(P.y)-174, z=P.z;
float aa=clamp(length(fwidth(P))*.4,.12,4.);
float3 navy=float3(.005,.022,.077);
float3 dark=float3(.007,.01,.014);
float3 gold=float3(.89,.5,.025);
float3 metal=float3(.17,.20,.23);
if(abs(y)<47.0 && x<-188.0 && z>74.0 && z<164.0) {
   float s=x+202., u=z-119.-.034*s;
   float t=1.-smoothstep(-20.,11.,s);
   c=lerp(c,navy,t*(1.-smoothstep(1.-aa,1.+aa,abs(u)-2.0)));
   c=lerp(c,gold,t*(1.-smoothstep(0.,aa,abs(u-4.4)-.72)));
   float seam=min(abs(s+.06*(z-130.)),min(abs(z-118.5),abs(x+245.0)));
   c *= 1.-.70*saturate(.32/aa)*(1.-smoothstep(.14,.14+aa,seam));
   float screw=length(float2(abs(frac((x+247.)/11.)-.5)*11.,z-116.6));
   c=lerp(c,metal,(1.-smoothstep(.36,.36+aa,screw))*saturate(.78/aa));
   if(x<-253.) {
      float intake=pow(pow(abs(y/17.5),3.4)+pow(abs((z-104.)/8.),3.4),1./3.4);
      float lip=1.-smoothstep(1.06,1.06+aa*.09,intake);
      c=lerp(c,metal,lip);
      float bars=saturate((2.-aa)*.5)*smoothstep(.22,.45,abs(frac(z*.34)-.5));
      c=lerp(c,dark*(.7+bars*2.),1.-smoothstep(.89,.9+.09*aa,intake));
      float inlet=length(float2((abs(y)-21.)*.27,(z-132.)*.15));
      c=lerp(c,navy,1.-smoothstep(.89,1.+aa*.18,inlet));
      c=lerp(c,dark,1.-smoothstep(.55,.66+aa*.18,inlet));
   }
   if(x>-238. && x<-211. && z>122. && z<145.) {
      float vent=abs(frac((x+236.+.21*(z-134.))/4.)-.5)*4.;
      float mask=smoothstep(1.,4.,min(x+238.,-211.-x))*saturate((9.-abs(z-134.))/2.);
      c=lerp(c,metal,mask*(1.-smoothstep(.5,.9+.25*aa,vent))*saturate(1.4/aa));
   }
}
return c;
""")
    for expr,pin in [(local,'P'),(under,'Coat')]:assert LIB.connect_material_expressions(expr,'',mat,pin)
    return mat

def add_trim(node,key,name,texture,under,pin):
    pos=node(u.MaterialExpressionWorldPosition,-1560,-660)
    local=node(u.MaterialExpressionTransformPosition,-1290,-660)
    local.set_editor_property('transform_source_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD)
    local.set_editor_property('transform_type',u.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    assert LIB.connect_material_expressions(pos,'',local,'')
    decal=node(u.MaterialExpressionTextureObject,-950,-410)
    decal.set_editor_property('texture',texture)
    combined=node(u.MaterialExpressionCustom,-415,-280)
    combined.set_editor_property('description','KDAB training trim')
    combined.set_editor_property('output_type',u.CustomMaterialOutputType.CMOT_FLOAT3)
    inputs=[]
    sources=[('P',local,''),('Under',under,pin),('Trim',decal,'')]
    for ident,_,_ in sources:
        param=u.CustomInput()
        param.set_editor_property('input_name',ident)
        inputs.append(param)
    combined.set_editor_property('inputs',inputs)
    gate='P.x>210 && P.z>120' if name=='Paint' else 'true'
    combined.set_editor_property('code',"""
float2 side = float2((P.x+50.0)/512.0,(284.0-P.z)/256.0);
float2 uv = clamp(side,0.001,0.999);
uv.y = uv.y*0.5 + (P.y < 0.0 ? 0.5 : 0.0);
float4 paint = Texture2DSample(Trim,TrimSampler,uv);
float width = (P.x>258.0 && P.z>185.0) ? 14.0 : 69.0;
bool gate = P.x>-49 && P.x<461 && P.z>30 && P.z<283 && abs(P.y)<width && ("""+gate+""");
return lerp(Under.rgb,paint.rgb,gate ? paint.a : 0.0);
""")
    for ident,source,channel in sources:
        assert LIB.connect_material_expressions(source,channel,combined,ident),ident
    return combined

def make(key,base,report,version,trims):
    name=base.get_name()
    folder=root+'/'+key
    dest=folder+'/'+name
    if dest in report:return u.load_asset(dest)
    tint,rough,metal,spec=profile(key,name)
    info=dict(source=base.get_path_name(),tint=tint,roughness=rough,metallic=metal,specular=spec,revision=version)
    has_trim=name in trim_slots.get(key,())
    if has_trim:info['trim']=trims[key].get_path_name()
    engine=key=='DA62' and name=='Paint'
    if engine:info['cowling']=True
    invert_v=key=='DA42' and name=='Texture_22a52d1203'
    if invert_v:info['invert_v']=True
    if assets.does_asset_exist(dest):
        m=u.load_asset(dest)
        assert isinstance(m,u.Material)
        if assets.get_metadata_tag(m,'KDABFinish')==version:
            report[dest]=info
            return m
        # Only the generated material graph with our ownership tag can be rebuilt.
        assert assets.get_metadata_tag(m,'KDABFinish'),dest
        LIB.delete_all_material_expressions(m)
    else:
        m=u.AssetToolsHelpers.get_asset_tools().create_asset(name,folder,u.Material,u.MaterialFactoryNew())
        assert m,dest
    m.set_editor_property('two_sided',True)
    m.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
    def node(cls,x,y):return LIB.create_material_expression(m,cls,x,y)
    def color(vals,x,y):
        q=node(u.MaterialExpressionConstant3Vector,x,y)
        q.set_editor_property('constant',u.LinearColor(*vals,1.))
        return q
    if tint is None:
        tex='DiamondPaint' if name=='M_DiamondBody' else name
        path=base.get_path_name().rsplit('/',1)[0]+'/TEX_'+tex
        texture=u.load_asset(path)
        assert isinstance(texture,u.Texture2D),path
        sample=node(u.MaterialExpressionTextureSample,-950 if has_trim else -450,-85)
        sample.set_editor_property('texture',texture)
        if invert_v:
            coords=node(u.MaterialExpressionTextureCoordinate,-1340,-80)
            coords.set_editor_property('v_tiling',-1.)
            assert LIB.connect_material_expressions(coords,'',sample,'UVs')
        if has_trim:assert LIB.connect_material_property(add_trim(node,key,name,trims[key],sample,'RGB'),'',u.MaterialProperty.MP_BASE_COLOR)
        else:assert LIB.connect_material_property(sample,'RGB',u.MaterialProperty.MP_BASE_COLOR)
    elif name=='Glass':
        # Proxy for a dark canopy. Keep depth and shadows for both capture paths.
        dark=color(tint,-740,-470)
        grazing=color((.156,.25,.34),-740,-260)
        term=node(u.MaterialExpressionFresnel,-740,-30)
        term.set_editor_property('exponent',3.4)
        term.set_editor_property('base_reflect_fraction',.04)
        mix=node(u.MaterialExpressionLinearInterpolate,-350,-175)
        for obj,pin in [(dark,'A'),(grazing,'B'),(term,'Alpha')]:
            assert LIB.connect_material_expressions(obj,'',mix,pin)
        assert LIB.connect_material_property(mix,'',u.MaterialProperty.MP_BASE_COLOR)
    else:
        plain=color(tint,-905 if has_trim or engine else -400,-70)
        if engine:plain=nacelle(node,plain)
        if has_trim:plain=add_trim(node,key,name,trims[key],plain,'')
        assert LIB.connect_material_property(plain,'',u.MaterialProperty.MP_BASE_COLOR)
    for i,(value,prop) in enumerate([(rough,u.MaterialProperty.MP_ROUGHNESS),
                                    (metal,u.MaterialProperty.MP_METALLIC),(spec,u.MaterialProperty.MP_SPECULAR)]):
        scalar=node(u.MaterialExpressionConstant,-380,170+i*110)
        scalar.set_editor_property('r',float(value))
        assert LIB.connect_material_property(scalar,'',prop)
    assets.set_metadata_tag(m,'KDABFinish',version)
    LIB.recompile_material(m)
    assert assets.save_loaded_asset(m,False),dest
    report[dest]=info
    return m

def prepare(surfaces,root_path):
    folder=Path(root_path)/'SourceAssets/Academy'
    data=(folder/'manifest.json').read_bytes()
    trims={k:load_trim(folder/info['file'],info) for k,info in json.loads(data).items()}
    revision=hashlib.sha256((Path(root_path)/'Scripts/optical_finishes.py').read_bytes()+data).hexdigest()[:16]
    log={}
    for key,items in surfaces.items():
        for info in items:
            mat=make(key,u.load_asset(info['path']),log,revision,trims)
            assert mat.get_name()==info['name']
            info['path']=mat.get_path_name()
    return log
