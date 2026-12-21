"""Replay graded vehicle poses for inspection. No map edits are saved."""
from pathlib import Path
import unreal as u,time,json,re,shutil
proj=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
folder=proj.parent/'Results/FlightReview'
u.AutomationScheduler.set_latent_command_timeout(2100.)
def vector(xyz):return u.Vector(xyz[0]*100.,-xyz[1]*100.,xyz[2]*100.)
@u.AutomationScheduler.add_latent_command
def capture():
    current=json.loads((folder/'Current.json').read_text())
    assert current['key'] in ['Proof','Film'] and re.fullmatch('[0-9a-f]{12}',current['token'])
    job=json.loads((folder/(current['key']+'.json')).read_text())
    assert current['token']==job['token']
    path=proj/'Saved/ReviewTemp'/current['token']
    path.mkdir(parents=True)
    subsystem=u.get_editor_subsystem(u.EditorActorSubsystem)
    editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
    by={a.get_actor_label():a for a in subsystem.get_all_level_actors()}
    world=editor.get_editor_world()
    tile=by['KD_USGS_3DTiles']
    feed=by['KD_LiveFeed']
    roof=by['KD_MicaPlex'].get_actor_location()
    assert feed.prepare_scenic_site(tile,True)
    tile.set_editor_property('update_in_editor',True)
    tile.set_editor_property('suspend_update',False)
    for key in ('C172P','DA42','DA62','A320neo','B739'):
        assert feed.pose_airframe(by['KD_'+key],key,1.,0.)
    for command in ('sg.ShadowQuality 3','sg.TextureQuality 3','sg.ViewDistanceQuality 3','r.MaxAnisotropy 8',
                    'r.MinScreenRadiusForDepthPrepass 0','r.Nanite.MaxPixelsPerEdge 0.5','r.Streaming.PoolSize 2048'):
        u.SystemLibrary.execute_console_command(world,command)
    camera=subsystem.spawn_actor_from_class(u.SceneCapture2D,roof)
    comp=camera.get_component_by_class(u.SceneCaptureComponent2D)
    target=u.RenderingLibrary.create_render_target2d(world,job['width'],job['height'],u.TextureRenderTargetFormat.RTF_RGBA16F)
    comp.set_editor_property('texture_target',target)
    comp.set_editor_property('capture_every_frame',False)
    comp.set_editor_property('capture_on_movement',False)
    comp.set_editor_property('capture_source',u.SceneCaptureSource.SCS_SCENE_COLOR_HDR)
    feed.advance_preview(tile,roof,True)
    start=time.monotonic()
    while time.monotonic()-start<8 or tile.get_editor_property('load_progress')<99.99:
        feed.advance_preview(tile,roof,False)
        assert time.monotonic()-start<55
        yield
    assert len(tile.get_components_by_class(u.PrimitiveComponent))==44
    print('REVIEW_TILES',tile.get_editor_property('load_progress'),job['token'])
    last=''
    count=0
    for index,frame in enumerate(job['frames']):
        if index%24==0:
            assert shutil.disk_usage(path).free>9*1024**3
            print('REVIEW_FRAME',index,frame['shot'])
        for sample,row in enumerate(frame['samples']):
            for key,state in row['planes'].items():
                plane=by['KD_'+key]
                assert feed.pose_airframe(plane,key,state['gear'],state['shaft_deg'])
                x,y,z,h,p,r=state['pose']
                rot=u.MathLibrary.compose_rotators(u.Rotator(0,0,180),u.Rotator(r,p,h-90))
                plane.set_actor_location_and_rotation(vector((x,y,z)),rot,False,True)
            eye=vector(row['eye'])
            aim=u.MathLibrary.find_look_at_rotation(eye,vector(row['goal']))
            camera.set_actor_location_and_rotation(eye,aim,False,True)
            comp.set_editor_property('fov_angle',float(row['fov']))
            if last!=frame['shot']:
                editor.set_level_viewport_camera_info(eye,aim)
                last=frame['shot']
                for _ in range(9):
                    comp.capture_scene()
                    yield
            # Flush component transforms, then capture this exact subframe.
            yield
            comp.capture_scene()
            yield
            if job.get('stream'):
                timer=time.monotonic()
                while True:
                    state=u.ReviewCapture.transfer_frame(target,current['token'],count)
                    if state==1:break
                    if state<0:raise ValueError('failed local film transfer '+str(count))
                    if time.monotonic()-timer>15:raise TimeoutError('consumer did not release a frame')
                    yield
            else:
                name=f'{index:04d}_{sample}.hdr'
                u.RenderingLibrary.export_render_target(world,target,str(path),name)
                assert (path/name).stat().st_size>1024
            count+=1
        if not job.get('stream'):(path/f'{index:04d}.ready').touch()
    subsystem.destroy_actor(camera)
    (path/'complete').write_text(str(count))
    print('REVIEW_COMPLETE',count)
