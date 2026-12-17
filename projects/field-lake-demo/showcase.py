"""Render overview and detail crops from the saved field-lake BLEND.

Run from the repository root:
  blender --background projects/field-lake-demo/assets/field-lake/model.blend \
    --python projects/field-lake-demo/showcase.py
This script writes only derived PNGs under the asset's ignored renders folder.
"""
from pathlib import Path

import bpy
from mathutils import Vector


asset_dir = Path(bpy.data.filepath).resolve().parent
output_dir = asset_dir / 'renders' / 'showcase'
output_dir.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 960
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.render.image_settings.color_depth = '8'
scene.render.filepath = str(output_dir / 'overview.png')
scene.view_settings.view_transform = 'AgX'
scene.world.color = (0.16, 0.19, 0.22)

for obj in list(scene.objects):
    if obj.type in {'CAMERA', 'LIGHT'}:
        bpy.data.objects.remove(obj, do_unlink=True)

camera_data = bpy.data.cameras.new('field_lake_showcase_camera')
camera = bpy.data.objects.new('field_lake_showcase_camera', camera_data)
scene.collection.objects.link(camera)
camera.data.type = 'ORTHO'
camera.data.lens = 50
camera.data.clip_start = 0.1
camera.data.clip_end = 2000
scene.camera = camera

key_data = bpy.data.lights.new('field_lake_showcase_key', type='AREA')
key = bpy.data.objects.new('field_lake_showcase_key', key_data)
scene.collection.objects.link(key)
key.data.shape = 'DISK'
key.data.color = (1.0, 0.87, 0.68)

fill_data = bpy.data.lights.new('field_lake_showcase_fill', type='AREA')
fill = bpy.data.objects.new('field_lake_showcase_fill', fill_data)
scene.collection.objects.link(fill)
fill.data.shape = 'DISK'
fill.data.color = (0.64, 0.82, 1.0)


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def render(name, target, direction, scale):
    target = Vector(target)
    direction = Vector(direction).normalized()
    camera.location = target + direction * scale * 2.5
    camera.data.ortho_scale = scale
    aim(camera, target)
    key.location = target + Vector((direction.x - 0.6, direction.y - 0.5, 1.5)) * scale
    key.data.energy = 60 * scale * scale
    key.data.size = scale * 0.9
    aim(key, target)
    fill.location = target + Vector((-direction.x - 0.2, -direction.y - 0.4, 0.7)) * scale
    fill.data.energy = 24 * scale * scale
    fill.data.size = scale * 1.1
    aim(fill, target)
    scene.render.filepath = str(output_dir / (name + '.png'))
    bpy.ops.render.render(write_still=True)


# Source geometry is in studs (0.28 m each), matching the Roblox target profile.
render('overview', (0, 0, 8), (1.0, -1.15, 1.0), 146)
render('lake-ducks', (0, 5, 2.2), (0.72, -0.45, 1.25), 51)
render('tree-close', (-36.4, 0.9, 10), (1.0, -1.0, 0.85), 34)
render('flowers-close', (37.5, 0, 3.4), (1.0, -1.0, 0.9), 19)
