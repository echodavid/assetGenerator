"""Create player-scale and overhead evidence views for the service composition."""
import bpy
from mathutils import Vector
from pathlib import Path
asset=Path(__file__).resolve().parent
bpy.ops.wm.open_mainfile(filepath=str(asset/'model.blend'))
scene=bpy.context.scene
scene.render.engine='CYCLES';scene.cycles.samples=12
scene.render.resolution_x=1100;scene.render.resolution_y=660;scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG';scene.world.color=(0.055,0.065,0.075)
for index,loc in enumerate(((-8,-4,11),(8,5,10),(0,0,30))):
 data=bpy.data.lights.new('service_softbox_%02d'%index,'AREA');data.energy=1000;data.shape='DISK';data.size=11
 obj=bpy.data.objects.new(data.name,data);scene.collection.objects.link(obj);obj.location=loc
 data_obj=obj;target=Vector((0,0,5));obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler()
data=bpy.data.cameras.new('service_evidence_camera');cam=bpy.data.objects.new('service_evidence_camera',data);scene.collection.objects.link(cam);scene.camera=cam;data.lens=30;data.clip_end=1000
for name,loc,target,lens in (
    ('entrance',(0,-38,8),(0,2,5),30),
    ('workshop',(10,-10,8),(9,6,4),34),
    ('overhead',(0,-1,46),(0,0,0),32)):
    cam.location=loc;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler();data.lens=lens
    scene.render.filepath=str(asset/'evidence'/(name+'.png'));bpy.ops.render.render(write_still=True)
