"""Render overview and close inspections for the Lower Manhattan district."""
from pathlib import Path
import bpy
from mathutils import Vector

STUD_M=0.28
asset_dir=Path(bpy.data.filepath).resolve().parent
output=asset_dir/'renders'/'showcase'
output.mkdir(parents=True,exist_ok=True)
scene=bpy.context.scene
scene.render.engine='BLENDER_EEVEE'
scene.render.resolution_x=1280
scene.render.resolution_y=960
scene.render.resolution_percentage=100
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.render.image_settings.color_depth='8'
scene.render.film_transparent=False
scene.view_settings.view_transform='AgX'
scene.world.color=(0.15,0.18,0.21)
for obj in list(scene.objects):
    if obj.type in {'CAMERA','LIGHT'}:
        bpy.data.objects.remove(obj,do_unlink=True)
camera_data=bpy.data.cameras.new('manhattan_showcase_camera')
camera=bpy.data.objects.new('manhattan_showcase_camera',camera_data)
scene.collection.objects.link(camera)
camera.data.type='ORTHO'
camera.data.clip_start=0.1
camera.data.clip_end=20000
scene.camera=camera
key_data=bpy.data.lights.new('manhattan_key','AREA')
key=bpy.data.objects.new('manhattan_key',key_data)
scene.collection.objects.link(key)
key.data.shape='DISK'
fill_data=bpy.data.lights.new('manhattan_fill','AREA')
fill=bpy.data.objects.new('manhattan_fill',fill_data)
scene.collection.objects.link(fill)
fill.data.shape='DISK'

def aim(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

def render(name,target_m,direction,scale_m):
    target=Vector(tuple(value/STUD_M for value in target_m))
    direction=Vector(direction).normalized()
    scale=scale_m/STUD_M
    camera.location=target+direction*scale*2.1
    camera.data.ortho_scale=scale
    aim(camera,target)
    key.location=target+Vector((direction.x-0.5,direction.y-0.5,1.3))*scale
    key.data.energy=60*scale*scale
    key.data.size=scale*0.55
    aim(key,target)
    fill.location=target+Vector((-direction.x-0.2,-direction.y-0.2,0.7))*scale
    fill.data.energy=24*scale*scale
    fill.data.size=scale*0.7
    aim(fill,target)
    scene.render.filepath=str(output/(name+'.png'))
    bpy.ops.render.render(write_still=True)

# All coordinates here are authored in meters and converted for the Roblox source scene.
render('overview',(0,0,150),(1.0,-1.2,1.05),2450)
render('twin-towers',(0,0,245),(1.0,-1.45,0.52),1050)
render('financial-district',(0,-330,90),(1.0,-1.25,0.58),900)
render('waterfront',(0,485,70),(-0.85,-1.0,0.55),1000)
