"""Capture frozen cubemap faces plus independent mesh QA views from the saved scene."""
from pathlib import Path
import json,unreal as u,time
proj=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
root=proj.parent
rig=json.loads((root/'Data/rig.json').read_text(encoding='utf8'))
airline='-OpticsAirline' in u.SystemLibrary.get_command_line()
scenic='-OpticsScenic' in u.SystemLibrary.get_command_line()
out=root/'Results'/('Scenery/Views' if scenic else 'JetReview' if airline else 'Capture')
out.mkdir(parents=True,exist_ok=True)
actors=u.get_editor_subsystem(u.EditorActorSubsystem)
by={a.get_actor_label():a for a in actors.get_all_level_actors()}
roof=by['KD_MicaPlex']
tile=by['KD_USGS_3DTiles']
world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
pos=roof.get_actor_location()
angles=[(0,0),(0,90),(0,180),(0,-90),(90,0),(-90,0)]
@u.AutomationScheduler.add_latent_command
def capture():
    for command in ('sg.ShadowQuality 3','sg.TextureQuality 3','sg.ViewDistanceQuality 3','r.MaxAnisotropy 8'):
        u.SystemLibrary.execute_console_command(world,command)
    u.SystemLibrary.execute_console_command(world,'r.MinScreenRadiusForDepthPrepass 0')
    u.SystemLibrary.execute_console_command(world,'r.Nanite.MaxPixelsPerEdge 0.5')
    tile.set_editor_property('update_in_editor',True)
    tile.set_editor_property('suspend_update',False)
    feed=by['KD_LiveFeed']
    if scenic:
        assert feed.prepare_scenic_site(tile,True)
        assert tile.get_editor_property('url').endswith('KDABTiles/Scenic.json')
        layout=json.loads((proj/'Content/KDABTiles/Scenic/parking.json').read_text())['aircraft']
        # EditorActorSubsystem omits the transient site actors.
        spawned=u.GameplayStatics.get_all_actors_of_class(world,u.StaticMeshActor)
        parked={a.get_actor_label():a for a in spawned if a.get_actor_label().startswith('Parked_')}
        print('PARKING_AUDIT',len(spawned),len(parked))
        assert len(layout)==len(parked)==42
        for point in layout:
            aircraft=parked['Parked_'+point['id']+'_'+point['model']]
            x,y,z=point['enu'];p=aircraft.get_actor_location()
            assert max(abs(x*100-p.x),abs(-100*y-p.y),abs(z*100-p.z))<.015
            n=len(aircraft.get_components_by_class(u.StaticMeshComponent))
            assert n==(2 if point['model']=='C172P' else 6),(point['model'],n)
        print('SCENIC_PARKED',len(parked))
    for key in ['C172P','DA42','DA62','A320neo','B739']:
        assert feed.pose_airframe(by['KD_'+key],key,float(key in ('C172P','DA42','B739')),27.)
    feed.advance_preview(tile,pos,True)
    actor=actors.spawn_actor_from_class(u.SceneCapture2D,pos)
    comp=actor.get_component_by_class(u.SceneCaptureComponent2D)
    size=rig['face_px']
    rt=u.RenderingLibrary.create_render_target2d(world,size,size,u.TextureRenderTargetFormat.RTF_RGBA16F)
    comp.set_editor_property('texture_target',rt)
    u.get_editor_subsystem(u.UnrealEditorSubsystem).set_level_viewport_camera_info(pos,roof.get_actor_rotation())
    start=time.monotonic()
    while time.monotonic()-start<8 or tile.get_editor_property('load_progress')<99.9:
        feed.advance_preview(tile,pos,False)
        if time.monotonic()-start>40:
            raise RuntimeError('Timed out waiting for the offline tileset')
        yield
    print('TILE_LOAD',tile.get_editor_property('load_progress'),len(tile.get_components_by_class(u.PrimitiveComponent)),tile.get_editor_property('url'))
    folder=proj/'Content/KDABTiles'
    expected=0
    for node in json.loads((folder/('Scenic.json' if scenic else 'tileset.json')).read_text())['root']['children']:
        with (folder/node['content']['uri']).open('rb') as stream:
            header=stream.read(20)
            info=json.loads(stream.read(int.from_bytes(header[12:16],'little')))
            expected+=sum(len(mesh['primitives']) for mesh in info['meshes'])
    assert len(tile.get_components_by_class(u.PrimitiveComponent))==expected
    comp.set_editor_property('capture_every_frame',False)
    comp.set_editor_property('capture_on_movement',False)
    comp.set_editor_property('capture_source',u.SceneCaptureSource.SCS_SCENE_COLOR_HDR)
    pp=comp.get_editor_property('post_process_settings')
    for k,z in [('auto_exposure_min_brightness',0.),('auto_exposure_max_brightness',0.),('auto_exposure_bias',0.),('motion_blur_amount',0.),('vignette_intensity',0.)]:
        pp.set_editor_property('override_'+k,True)
        pp.set_editor_property(k,z)
    comp.set_editor_property('post_process_settings',pp)
    views=[('face'+str(i),pos,u.Rotator(0,p,y),rig['face_fov']) for i,(p,y) in enumerate(angles)]
    def enu(x,y,z):return u.Vector(x*100.,-y*100.,z*100.)
    for name,eye,goal,fov in [
        ('WestRoof',pos,enu(275,175,0),32.),
        ('Runway',pos,enu(740,-95,1),23.),
        ('Tower',enu(300,-142,28),enu(222,-114,16),40.),
        ('Complex',enu(454,-166,42),enu(303,-89,5),68.),
        ('Apron',enu(-95,262,45),enu(-258,458,6),58.),
        ('Sightline',pos,enu(222,-114,11),6.),
        ('Storage',enu(1355,297,18),enu(1259,295,0),56.),
        ('Dock',enu(1490.,360.,4.),enu(1475.,352.,3.4),59.),
        ('Locker',enu(1317.,307.,2.),enu(1309.,306.,.8),60.),
        ('Gable',enu(1236.,217.,27.),enu(1197.,215.,5.),49.),
        ('Lobby',enu(1416.,437.,3.),enu(1428.,422.,2.),62.),
        ('Lab',enu(1503,406,24),enu(1456,347,3),57.),
        ('Crosswind',enu(961,-730,122),enu(717,-45,0),54.),
        ('Taxiway',enu(983,245,84),enu(406,27,0),49.),
        ('Wind',enu(536,-305,3),enu(540,-285,2),49.),
        ('Board',enu(443,-306,0),enu(458,-299,-.6),38.),
        ('Campus',enu(1285,325,65),enu(1440,410,7),52.),
        ('NorthLot',enu(1380,469,23),enu(1423,438,1),59.),
        ('Entry',enu(1399,442,5),enu(1426,425,3),53.),
        ('MastDown',pos,enu(1403,432,0),72.),
        ('Airfield',enu(2140,353,380),enu(20,10,0),60.)]:
        views.append((name,eye,u.MathLibrary.find_look_at_rotation(eye,goal),fov))
    if scenic:
        matched={'WestRoof','Runway','Tower','Apron','Complex','Sightline','Airfield','Crosswind','Taxiway','NorthLot'}
        views=[v for v in views if v[0] in matched]
        def stand(x,y,z):
            return enu(620.+.921638*x-.38805*y,810.+.38805*x+.921638*y,z)
        for tag,eye,target,fov in [
            ('Stadium',enu(-1080.,540.,220.),enu(-1456.,849.,14.),93.),
            ('Deck',enu(-1251.,810.,56.),enu(-1430.,930.,31.),50.),
            ('Far',pos,enu(-1455.,905.,12.),16.),
            ('TowerRear',enu(254.,-161.,24.),enu(235.,-105.,4.),64.),
            ('Gates',enu(-86.,316.,108.),enu(-272.,440.,5.),58.),
            ('Pier',enu(-378.,275.,79.),enu(-286.,433.,6.),67.),
            ('Concourse',enu(-375.,642.,72.),enu(-263.,534.,7.),78.),
            ('GateView',enu(-351.,354.,6.),enu(-337.,441.,4.),52.),
            ('GateEngine',enu(-193.,352.,4.),enu(-242.,374.,4.),55.),
            ('NorthTaxi',stand(-167.,-241.,23.),stand(-84.,-100.,.1),56.),
            ('RampHigh',stand(-151.,-371.,172.),stand(-75.,-87.,.1),44.),
            ('RampDetail',stand(-89.9,-226.,2.5),stand(-104.,-187.,1.),49.),
            ('Diamonds',stand(-67.,-223.,5.5),stand(-49.,-186.,1.2),49.),
            ('RampRoof',pos,stand(-78.,-109.,2.),12.),
            ('Grove',enu(900.,530.,110.),enu(970.,654.,1.),58.)]:
            views.append((tag,eye,u.MathLibrary.find_look_at_rotation(eye,target),fov))
    elif airline:views.clear()
    for name in ['C172P','DA42','DA62','B739','A320neo']:
        if scenic:continue
        if airline and name not in ('B739','A320neo'):continue
        plane=by['KD_'+name]
        center,extent=plane.get_actor_bounds(False)
        dist=max(extent.x,extent.y)
        eye=center+plane.get_actor_forward_vector()*(-2.8*dist)+plane.get_actor_right_vector()*(2.6*dist)+plane.get_actor_up_vector()*(.85*dist)
        views.append((name,eye,u.MathLibrary.find_look_at_rotation(eye,center),42.))
        eye=center+plane.get_actor_forward_vector()*(-1.76*dist)+plane.get_actor_right_vector()*(.61*dist)+plane.get_actor_up_vector()*(.088*dist)
        views.append((name+'Nose',eye,u.MathLibrary.find_look_at_rotation(eye,center),37.))
        if airline:
            if name=='B739':
                slots=plane.get_component_by_class(u.StaticMeshComponent)
                assert {slots.get_material(i).get_name() for i in range(slots.get_num_materials())}.issuperset({'Fuselage','Fin','Nacelle'})
            for suffix,x,y,z,fov in [('Left',0,3.35,.05,38.),('Right',0,-3.35,.05,38.),('Ramp',-2.1,-2.32,-.12,42.)]:
                eye=center+plane.get_actor_forward_vector()*(x*dist)+plane.get_actor_right_vector()*(y*dist)+plane.get_actor_up_vector()*(z*dist)
                views.append((name+suffix,eye,u.MathLibrary.find_look_at_rotation(eye,center),fov))
            if name=='B739':
                forward,right,up=plane.get_actor_forward_vector(),plane.get_actor_right_vector(),plane.get_actor_up_vector()
                for suffix,x,y,z,dx,dy,dz,fov in [('Cockpit',-1510,0,395,-560,1740,30,43.),('Tail',1590,0,801,690,1670,250,45.),('Engine',-403,513,195,-630,517,0,41.),('Front',-1048,0,397,-260,-1950,110,39.)]:
                    at=plane.get_actor_location()+forward*x+right*y+up*z
                    eye=at+forward*dx+right*dy+up*dz
                    views.append((name+suffix,eye,u.MathLibrary.find_look_at_rotation(eye,at),fov))
        if name in ('C172P','DA42','DA62'):
            for suffix,sign in [('Port',1.),('Starboard',-1.)]:
                eye=center+plane.get_actor_right_vector()*(sign*2.68*dist)+plane.get_actor_up_vector()*(.28*dist)+plane.get_actor_forward_vector()*(.09*dist)
                views.append((name+suffix,eye,u.MathLibrary.find_look_at_rotation(eye,center),38.))
    for name,eye,rot,fov in views:
        actor.set_actor_location_and_rotation(eye,rot,False,True)
        comp.set_editor_property('fov_angle',float(fov))
        for _ in range(4):
            comp.capture_scene()
            yield
        u.RenderingLibrary.export_render_target(world,rt,str(out),name+'.hdr')
        print('SENSOR_FRAME',name,eye,rot)
        yield
    actors.destroy_actor(actor)
