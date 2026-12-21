"""Image-only inspection of contact, attitude and materials. No editor changes saved."""
from pathlib import Path
import json,unreal as u,time,math
root=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).parent
@u.AutomationScheduler.add_latent_command
def evaluate():
    jobs=json.loads((root/'Data/stances.json').read_text())
    out=root/'Results/Stance'
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    by={a.get_actor_label():a for a in actors.get_all_level_actors()}
    tile=by['KD_USGS_3DTiles']
    feed=by['KD_LiveFeed']
    # Preload every section before the tile/shader warm-up. A cold first frame
    # with only propellers or wheels biases both review and optical evaluation.
    for key in ['C172P','DA42','DA62','A320neo','B739']:
        assert feed.pose_airframe(by['KD_'+key],key,1.,0.)
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    for command in ('sg.ShadowQuality 3','sg.TextureQuality 3','sg.ViewDistanceQuality 3','r.MaxAnisotropy 8'):
        u.SystemLibrary.execute_console_command(world,command)
    pos=by['KD_MicaPlex'].get_actor_location()
    tile.set_editor_property('update_in_editor',True)
    tile.set_editor_property('suspend_update',False)
    feed.advance_preview(tile,pos,True)
    actor=actors.spawn_actor_from_class(u.SceneCapture2D,pos)
    comp=actor.get_component_by_class(u.SceneCaptureComponent2D)
    rt=u.RenderingLibrary.create_render_target2d(world,1280,640,u.TextureRenderTargetFormat.RTF_RGBA16F)
    comp.set_editor_property('texture_target',rt)
    comp.set_editor_property('capture_every_frame',False)
    comp.set_editor_property('capture_on_movement',False)
    comp.set_editor_property('capture_source',u.SceneCaptureSource.SCS_SCENE_COLOR_HDR)
    start=time.monotonic()
    while time.monotonic()-start<6 or tile.get_editor_property('load_progress')<99.99:
        feed.advance_preview(tile,pos,False)
        assert time.monotonic()-start<32
        yield
    print('STANCE_LOAD',tile.get_editor_property('load_progress'),len(tile.get_components_by_class(u.PrimitiveComponent)))
    for job in jobs:
        a=by['KD_'+job['key']]
        for k in ['C172P','DA42','DA62','A320neo','B739']:
            by['KD_'+k].static_mesh_component.set_visibility(k==job['key'],True)
        assert feed.pose_airframe(a,job['key'],job['gear'],job['shaft_deg'])
        x,y,z,heading,pitch,roll=job['pose']
        loc=u.Vector(x*100,-y*100,z*100)
        rot=u.MathLibrary.compose_rotators(u.Rotator(0,0,180),u.Rotator(roll,pitch,heading-90))
        a.set_actor_location_and_rotation(loc,rot,False,True)
        heading=math.radians(heading)
        F=u.Vector(math.sin(heading),-math.cos(heading),0)
        R=u.Vector(math.cos(heading),math.sin(heading),0)
        Z=u.Vector(0,0,1)
        center,extent=a.get_actor_bounds(False)
        size=max(extent.x,extent.y)
        phase=job['phase']
        forward,side,up={'taxi':(.7,-3.5,.15),'rotation':(.1,3.7,.24),'climb':(-2.25,-3.1,.9),
                         'turn':(2.3,-3.15,-.85),'touchdown':(1.8,3.4,.35)}[phase]
        eye=loc+(F*forward+R*side+Z*up)*size
        u.get_editor_subsystem(u.UnrealEditorSubsystem).set_level_viewport_camera_info(eye,u.MathLibrary.find_look_at_rotation(eye,center))
        actor.set_actor_location_and_rotation(eye,u.MathLibrary.find_look_at_rotation(eye,center),False,True)
        comp.set_editor_property('fov_angle',43.)
        for _ in range(12 if phase=='taxi' else 5):
            comp.capture_scene()
            yield
        name=job['key']+'_'+phase
        u.RenderingLibrary.export_render_target(world,rt,str(out),name+'.hdr')
        print('STANCE_SAVED',name,loc,rot)
        yield
    actors.destroy_actor(actor)
