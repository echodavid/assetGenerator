"""Render three composed hero views of the Roman Colosseum demo asset.

Usage: blender --background model.blend --python this_file.py -- model.blend
The PNGs are written alongside the asset's standard inspection renders.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
model = Path(args[0] if args else bpy.data.filepath).resolve()
if not model.is_file():
    raise FileNotFoundError('No existe el .blend del Coliseo: ' + str(model))
bpy.ops.wm.open_mainfile(filepath=str(model))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 1280
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.film_transparent = False
scene.view_settings.view_transform = 'AgX'
if scene.world is None:
    scene.world = bpy.data.worlds.new('Colosseum_Hero_World')
scene.world.use_nodes = True
background = scene.world.node_tree.nodes.get('Background')
background.inputs['Color'].default_value = (.055, .065, .08, 1)
background.inputs['Strength'].default_value = .7

def add_area(name, location, target, power, size, color):
    bpy.ops.object.light_add(type='AREA', location=location)
    light = bpy.context.object
    light.name = name
    light.data.energy = power
    light.data.shape = 'DISK'
    light.data.size = size
    light.data.color = color
    light.rotation_euler = (Vector(target) - light.location).to_track_quat('-Z', 'Y').to_euler()
    return light

add_area('Hero_Key_Warm', (-55, -20, 88), (0, 0, 15), 46000, 65, (1.0, .77, .53))
add_area('Hero_Fill_Cool', (70, 35, 58), (0, 0, 20), 26000, 75, (.62, .76, 1.0))
add_area('Hero_Rim', (5, 105, 85), (0, 0, 22), 34000, 55, (1.0, .53, .24))

output = model.parent / 'renders'
output.mkdir(exist_ok=True)
views = [
    ('interior-arena-north.png', (0, -19, 5), (0, 48, 18), 28),
    ('interior-arena-south.png', (0, 19, 5), (0, -48, 18), 28),
    ('exterior-courtyard.png', (230, -300, 190), (0, 0, 25), 50),
]
for filename, position, target, lens in views:
    bpy.ops.object.camera_add(location=position)
    camera = bpy.context.object
    camera.name = 'HeroCamera_' + filename.replace('.png', '')
    camera.data.lens = lens
    camera.data.clip_start = .1
    camera.data.clip_end = 1000
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera
    scene.render.filepath = str(output / filename)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(camera, do_unlink=True)

# Technical cutaway: hide above-ground meshes only in this render so reviewers
# can inspect the underground floor plan; the saved model and exports are untouched.
for obj in scene.objects:
    if obj.type == 'MESH' and obj.name != 'Colosseum_Hypogeum_Passages':
        obj.hide_render = True
underground_camera_location = (0, 0, 48)
underground_target = (0, 0, -3.2)
bpy.ops.object.light_add(type='AREA', location=(0, -8, 30))
underground_fill = bpy.context.object
underground_fill.name = 'Hypogeum_Cutaway_Fill'
underground_fill.data.energy = 85000
underground_fill.data.shape = 'DISK'
underground_fill.data.size = 48
underground_fill.data.color = (1.0, .72, .46)
underground_fill.rotation_euler = (Vector(underground_target) - underground_fill.location).to_track_quat('-Z', 'Y').to_euler()
bpy.ops.object.camera_add(location=underground_camera_location)
camera = bpy.context.object
camera.name = 'HeroCamera_HypogeumCutaway'
camera.data.type = 'ORTHO'
camera.data.ortho_scale = 94
camera.data.clip_start = .1
camera.data.clip_end = 1000
camera.rotation_euler = (Vector(underground_target) - camera.location).to_track_quat('-Z', 'Y').to_euler()
scene.camera = camera
scene.render.filepath = str(output / 'hypogeum-cutaway.png')
bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(camera, do_unlink=True)

print('Roman Colosseum hero PNGs saved in', output)
