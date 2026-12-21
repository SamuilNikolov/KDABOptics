from pathlib import Path
import json,unreal as u,traceback,math
proj=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
root=proj.parent
def read(name):return json.loads((root/'Data'/name).read_text(encoding='utf8'))
cfg,rig=read('scene.json'),read('rig.json')
level=u.get_editor_subsystem(u.LevelEditorSubsystem)
actors=u.get_editor_subsystem(u.EditorActorSubsystem)
stage='/Game/Maps/Observatory'
report={}
def v(x):return u.Vector(*map(float,x))
def arr(x):return [x.x,x.y,x.z]
def spawn(cls,label,group,loc=(0,0,0),rot=(0,0,0),key=None):
    a=actors.spawn_actor_from_class(cls,v(loc),u.Rotator(*map(float,rot)))
    assert a,label
    a.set_actor_label(label);a.set_folder_path(group)
    if key:
        a.set_editor_property('tags',[u.Name('optics:'+key)])
        a.root_component.set_mobility(u.ComponentMobility.MOVABLE)
    return a
def setp(o,**kw):
    for k,x in kw.items():o.set_editor_property(k,x)
try:
    variants={}
    for file in sorted((root/'SourceAssets/Optical').glob('Lab*/*.obj')):
        label=file.stem
        folder='/Game/Aircraft/'+label
        ref=folder+'/'+label
        if not u.EditorAssetLibrary.does_asset_exist(ref):
            task=u.AssetImportTask()
            opts=u.FbxImportUI()
            setp(opts,import_mesh=True,import_as_skeletal=False,import_materials=True,import_textures=True)
            setp(opts.get_editor_property('static_mesh_import_data'),combine_meshes=True)
            setp(task,filename=str(file),destination_path=folder,automated=True,save=True,options=opts)
            u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
            assert u.EditorAssetLibrary.does_asset_exist(ref),str(task.imported_object_paths)
        variants[label[3:]]=ref
        mesh=u.load_asset(ref)
        for slot in mesh.get_editor_property('static_materials'):
            mat=slot.get_editor_property('material_interface')
            if isinstance(mat,u.Material) and mat.get_path_name().startswith(folder+'/') and not mat.get_editor_property('two_sided'):
                mat.set_editor_property('two_sided',True)
                u.MaterialEditingLibrary.recompile_material(mat)
                u.EditorAssetLibrary.save_loaded_asset(mat)
    report['variants']=variants
    src=root/'SourceAssets/Cessna/C172Airframe.obj'
    dest='/Game/Aircraft/C172Airframe'
    asset=dest+'/C172Airframe'
    if src.exists() and not u.EditorAssetLibrary.does_asset_exist(asset):
        task=u.AssetImportTask()
        opts=u.FbxImportUI()
        setp(opts,import_mesh=True,import_as_skeletal=False,import_materials=True,import_textures=True)
        setp(opts.get_editor_property('static_mesh_import_data'),combine_meshes=True)
        setp(task,filename=str(src),destination_path=dest,automated=True,save=True,options=opts)
        u.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        assert u.EditorAssetLibrary.does_asset_exist(asset),str(task.imported_object_paths)
    if u.EditorAssetLibrary.does_asset_exist(stage):
        assert level.load_level(stage)
        for actor in actors.get_all_level_actors():
            if actor.get_actor_label().startswith('KD_'):actors.destroy_actor(actor)
    else: assert level.new_level(stage,False)
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    setp(world.get_world_settings(),enable_world_bounds_checks=False)
    geo=spawn(u.CesiumGeoreference,'KD_Origin','01 • Site')
    geo.set_origin_longitude_latitude_height(v(cfg['origin']))
    def world(llh):return arr(geo.transform_longitude_latitude_height_position_to_unreal(v(llh)))
    loc=world(cfg['mount'])
    report['mount_cm']=loc
    report['registration_error_cm']=math.dist(loc,cfg['check_esu_cm'])
    assert report['registration_error_cm']<1
    tile=spawn(u.Cesium3DTileset,'KD_USGS_3DTiles','01 • Site')
    tile.set_georeference(geo)
    tile.set_editor_property('tileset_source',u.TilesetSource.FROM_URL)
    tile.set_editor_property('url',(proj/'Content/KDABTiles/tileset.json').as_uri())
    setp(tile,maximum_screen_space_error=2.0,enable_frustum_culling=False,enable_fog_culling=False,
         create_physics_meshes=False,create_nav_collision=False)
    # The local tile generator reserves the glTF BLEND slot exclusively for
    # cutout foliage. This material writes depth for the optical occlusion test.
    mpath='/Game/Site/M_Foliage'
    if not u.EditorAssetLibrary.does_asset_exist(mpath):
        mat=u.AssetToolsHelpers.get_asset_tools().create_asset('M_Foliage','/Game/Site',u.Material,u.MaterialFactoryNew())
        setp(mat,blend_mode=u.BlendMode.BLEND_MASKED,two_sided=True,opacity_mask_clip_value=.36)
        lib=u.MaterialEditingLibrary
        m=lib.create_material_expression(mat,u.MaterialExpressionTextureSampleParameter2D,-410,0)
        setp(m,parameter_name='baseColorTexture',texture=u.load_asset('/Engine/EngineResources/WhiteSquareTexture'))
        assert lib.connect_material_property(m,'RGB',u.MaterialProperty.MP_BASE_COLOR)
        assert lib.connect_material_property(m,'A',u.MaterialProperty.MP_OPACITY_MASK)
        for i,(value,target) in enumerate([(.93,u.MaterialProperty.MP_ROUGHNESS),(.09,u.MaterialProperty.MP_SPECULAR)]):
            const=lib.create_material_expression(mat,u.MaterialExpressionConstant,-250,360+i*80)
            setp(const,r=value)
            assert lib.connect_material_property(const,'',target)
        lib.recompile_material(mat)
        assert u.EditorAssetLibrary.save_loaded_asset(mat)
    tile.set_editor_property('translucent_material',u.load_asset(mpath))
    report['foliage_material']=tile.get_editor_property('translucent_material').get_path_name()
    report['url']=tile.get_editor_property('url')
    sun=spawn(u.DirectionalLight,'KD_Sun','02 • Atmosphere',(0,0,30000),(0,-39,133))
    light=sun.get_component_by_class(u.DirectionalLightComponent)
    light.set_mobility(u.ComponentMobility.MOVABLE)
    setp(light,intensity=65000.,atmosphere_sun_light=True,cast_shadows=True,
         dynamic_shadow_distance_movable_light=52000.,dynamic_shadow_cascades=4)
    spawn(u.SkyAtmosphere,'KD_Sky','02 • Atmosphere')
    sky=spawn(u.SkyLight,'KD_Fill','02 • Atmosphere',(0,0,30000))
    skyc=sky.get_component_by_class(u.SkyLightComponent)
    skyc.set_mobility(u.ComponentMobility.MOVABLE)
    setp(skyc,real_time_capture=True,intensity=1.25)
    fog=spawn(u.ExponentialHeightFog,'KD_Haze','02 • Atmosphere')
    haze=fog.get_component_by_class(u.ExponentialHeightFogComponent)
    haze.set_mobility(u.ComponentMobility.MOVABLE)
    setp(haze,fog_density=.007,fog_height_falloff=.10,
         fog_inscattering_luminance=u.LinearColor(3800.,4850.,6100.,1.),
         directional_inscattering_luminance=u.LinearColor(.016,.014,.012,1.))
    frame=spawn(u.TargetPoint,'KD_MicaPlex','03 • Station',loc,(0,0,rig['heading_deg']-90),'rig')
    report['cameras']=[]
    for k in rig['cameras']:
        a=spawn(u.CameraActor,'KD_'+k['id'],'03 • Station',loc,key=k['id'])
        a.attach_to_actor(frame,'',u.AttachmentRule.KEEP_RELATIVE,u.AttachmentRule.KEEP_RELATIVE,u.AttachmentRule.KEEP_RELATIVE,False)
        a.set_actor_relative_location(v([x*100 for x in k['offset_fru_m']]),False,True)
        a.set_actor_relative_rotation(u.Rotator(k['roll'],k['pitch'],k['yaw']),False,True)
        setp(a.get_component_by_class(u.CameraComponent),field_of_view=90.,aspect_ratio=1.,constrain_aspect_ratio=True)
        report['cameras'].append(dict(id=k['id'],loc=arr(a.get_actor_location()),forward=arr(a.get_actor_forward_vector())))
    report['aircraft']={}
    report['surfaces']={}
    report['resident_textures']=[]
    for item in cfg['aircraft']:
        key=item['id'];mesh=u.load_asset(variants.get(key,asset if key=='C172P' and src.exists() else item['mesh']))
        assert mesh,key
        a=spawn(u.StaticMeshActor,'KD_'+key,'04 • Fleet',world(item['llh']),(0,0,0),key)
        a.static_mesh_component.set_static_mesh(mesh)
        # The offscreen scene captures are not reliable streaming viewpoints.
        # Keep the modest active fleet's textures resident at their authored mip.
        folder=mesh.get_path_name().rsplit('/',1)[0]
        for ref in u.EditorAssetLibrary.list_assets(folder,recursive=False):
            if '/TEX_' not in ref:continue
            texture=u.load_asset(ref)
            if not isinstance(texture,u.Texture2D):continue
            if not texture.get_editor_property('never_stream'):
                texture.set_editor_property('never_stream',True)
                assert u.EditorAssetLibrary.save_loaded_asset(texture)
            report['resident_textures'].append(ref)
        if key=='DA62' and key in variants:
            folder='/Game/Aircraft/LabDA62'
            asset_name='M_DiamondBody'
            path=folder+'/'+asset_name
            if not u.EditorAssetLibrary.does_asset_exist(path):
                factory=u.MaterialFactoryNew()
                body=u.AssetToolsHelpers.get_asset_tools().create_asset(asset_name,folder,u.Material,factory)
                body.set_editor_property('two_sided',True)
                lib=u.MaterialEditingLibrary
                base=lib.create_material_expression(body,u.MaterialExpressionTextureSample,-320,0)
                base.set_editor_property('texture',u.load_asset(folder+'/TEX_DiamondPaint'))
                assert lib.connect_material_property(base,'RGB',u.MaterialProperty.MP_BASE_COLOR)
                lib.recompile_material(body)
                u.EditorAssetLibrary.save_loaded_asset(body)
            report['diamond_slots']=[]
            for i,slot in enumerate(mesh.get_editor_property('static_materials')):
                mat=slot.get_editor_property('material_interface')
                report['diamond_slots'].append(mat.get_name() if mat else None)
                if mat and mat.get_name()=='Demonstrator':
                    a.static_mesh_component.set_material(i,u.load_asset(path))
        a.set_actor_enable_collision(False)
        report['surfaces'][key]=[]
        for i in range(a.static_mesh_component.get_num_materials()):
            surface=a.static_mesh_component.get_material(i)
            if surface:
                # FBX imports MTL d=1 as translucent here, losing depth and shadows even
                # on the fuselage and tyres. All selected exterior slots are solid,
                # including tinted opaque glazing proxies with no cabin model.
                if isinstance(surface,u.Material) and surface.get_path_name().startswith('/Game/Aircraft/'):
                    if (surface.get_editor_property('blend_mode')!=u.BlendMode.BLEND_OPAQUE
                            or not surface.get_editor_property('two_sided')):
                        surface.set_editor_property('blend_mode',u.BlendMode.BLEND_OPAQUE)
                        surface.set_editor_property('two_sided',True)
                        u.MaterialEditingLibrary.recompile_material(surface)
                        assert u.EditorAssetLibrary.save_loaded_asset(surface)
                report['surfaces'][key].append(dict(slot=i,name=surface.get_name(),type=surface.get_class().get_name(),
                    blend=str(surface.get_editor_property('blend_mode')) if isinstance(surface,u.Material) else None,
                    path=surface.get_path_name()))
        center,ext=a.get_actor_bounds(False)
        dim=[x*.02 for x in arr(ext)]
        report['aircraft'][key]=dict(size_m=dim,base_offset_cm=center.z-ext.z-a.get_actor_location().z,materials=a.static_mesh_component.get_num_materials())
        assert max(abs(x-y) for x,y in zip(dim,item['dimensions']))<.1,(key,dim)
        rot=u.Rotator(item['roll'],item['pitch'],item['heading']-90)
        rot=geo.transform_east_south_up_rotator_to_unreal(rot,a.get_actor_location())
        a.set_actor_rotation(u.MathLibrary.compose_rotators(u.Rotator(0,0,180),rot),False)
    spawn(u.OpticsFeed,'KD_LiveFeed','05 • Control')
    u.get_editor_subsystem(u.UnrealEditorSubsystem).set_level_viewport_camera_info(v(loc),u.Rotator(0,1,rig['heading_deg']-90))
    assert level.save_current_level()
    report['saved']=True
except Exception:
    report['failure']=traceback.format_exc()
    raise
finally:
    (root/'Results'/'assembly.json').write_text(json.dumps(report,indent=2),encoding='utf8')
